"""Phase 4 — Comparison report orchestration driver.

Pure-Python orchestration. **Does not invoke any agent or LLM.** The writer
agent (``frtb-comparison-writer``) is human-in-the-loop: this driver prepares
inputs, runs the validator, and produces a re-write hint file the agent (or
its operator) consumes on the next iteration.

Flow per ``run(report_name)`` invocation:

1. Sanity-check Layer A alignment files exist (warn + return error if missing).
2. Ensure every registered cluster has a context bundle on disk; regenerate
   any that are missing. Stale-bundle detection (parsed-hash drift) is left
   to the human for now — call ``compare context --all`` manually after a
   parse refresh. Logged as a Phase 4 deviation, see IR04.
3. Locate the cards file:
   - ``reports/<report>/cards.jsonl`` (canonical) if present, else
   - ``reports/<report>/.in_progress/cards.jsonl`` (writer scratch).
   - If neither: emit a "no cards yet — invoke the writer agent" handoff and
     exit ``2``.
4. Run the validator programmatically. Write ``cards.valid.jsonl``,
   ``cards.failed.jsonl``, ``report.json``.
5. If clean: optionally promote scratch → canonical (atomic rename) when the
   writer left its output in ``.in_progress/``. Exit ``0``.
6. If failed: write ``rewrite_hints.md`` grouped by cluster with violation
   codes and snippets. Append to ``run_<timestamp>.log``. Exit ``1`` with a
   stop-and-handoff message.

The driver never loops on its own. The N=3 iteration cap lives in the
operator's workflow, not in code.
"""

from __future__ import annotations

import datetime as _dt
import shutil
from collections import defaultdict
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from frtb_align.common.io import read_jsonl, write_jsonl_atomic
from frtb_align.compare.context import write_bundle
from frtb_align.compare.schema import ComparisonCard
from frtb_align.compare.taxonomy import CLUSTERS
from frtb_align.validate.run import (
    DEFAULT_GROUNDING_THRESHOLD,
    DEFAULT_PARSED_DIR,
    load_parsed_indexes,
    validate_cards,
)
from frtb_align.validate.schema import ValidationReport, Violation

DEFAULT_REPORTS_DIR = Path("reports")
DEFAULT_ALIGN_DIR = Path("data/alignments")
DEFAULT_BUNDLE_DIR = Path("data/compare/eu_vs_us2026/context")

# Layer A alignment files required for the EU vs US 2026 report.
ALIGNMENT_FILES: tuple[str, ...] = (
    "EU_vs_US_NPR_2026.jsonl",
    "US_NPR_2026_vs_EU.jsonl",
)


# --------------------------------------------------------------------------- #
# Result types                                                                 #
# --------------------------------------------------------------------------- #


Outcome = Literal["clean", "violations", "no_cards", "infrastructure"]


class RunResult:
    """Plain dataclass-ish container; intentionally a regular class so callers
    can compose more fields without churn."""

    def __init__(
        self,
        *,
        outcome: Outcome,
        exit_code: int,
        report: ValidationReport | None,
        messages: list[str],
        log_path: Path | None,
        hints_path: Path | None,
    ) -> None:
        self.outcome = outcome
        self.exit_code = exit_code
        self.report = report
        self.messages = messages
        self.log_path = log_path
        self.hints_path = hints_path


# --------------------------------------------------------------------------- #
# Input checks                                                                 #
# --------------------------------------------------------------------------- #


def check_alignments(align_dir: Path = DEFAULT_ALIGN_DIR) -> list[str]:
    """Return a list of missing alignment file names (empty = all present)."""
    return [name for name in ALIGNMENT_FILES if not (align_dir / name).exists()]


def ensure_bundles(
    bundle_dir: Path = DEFAULT_BUNDLE_DIR, regenerate_missing: bool = True
) -> tuple[list[str], list[str]]:
    """Ensure a bundle JSON exists per cluster.

    Returns ``(regenerated, missing_after)`` lists of cluster ids.
    """
    bundle_dir.mkdir(parents=True, exist_ok=True)
    regenerated: list[str] = []
    still_missing: list[str] = []
    for cluster in CLUSTERS:
        path = bundle_dir / f"{cluster.cluster_id}.json"
        if path.exists():
            continue
        if regenerate_missing:
            write_bundle(cluster.cluster_id, path)
            regenerated.append(cluster.cluster_id)
        else:
            still_missing.append(cluster.cluster_id)
    return regenerated, still_missing


# --------------------------------------------------------------------------- #
# Cards I/O                                                                    #
# --------------------------------------------------------------------------- #


def locate_cards_file(report_dir: Path) -> tuple[Path | None, bool]:
    """Return ``(path, is_scratch)``. ``path`` is None when no cards file exists."""
    final = report_dir / "cards.jsonl"
    if final.exists():
        return final, False
    scratch = report_dir / ".in_progress" / "cards.jsonl"
    if scratch.exists():
        return scratch, True
    return None, False


def load_cards(path: Path) -> list[ComparisonCard]:
    cards: list[ComparisonCard] = []
    for i, row in enumerate(read_jsonl(path)):
        try:
            cards.append(ComparisonCard.model_validate(row))
        except ValidationError as exc:
            raise ValueError(f"card #{i} in {path} failed schema validation: {exc}") from exc
    return cards


# --------------------------------------------------------------------------- #
# Hint file                                                                    #
# --------------------------------------------------------------------------- #


def render_rewrite_hints(
    report: ValidationReport, failed_cards: list[ComparisonCard]
) -> str:
    """Render a Markdown brief the writer agent (or its operator) can act on.

    Groups failures by ``(cluster, card_id)`` and lists violation codes plus
    representative snippets so the agent does not have to re-derive intent.
    """
    by_card: dict[str, list[Violation]] = defaultdict(list)
    for v in report.violations:
        by_card[v.card_id].append(v)
    card_by_id = {c.card_id: c for c in failed_cards}

    lines: list[str] = []
    lines.append(f"# Rewrite hints — {report.report}")
    lines.append("")
    lines.append(
        f"Validator: {report.method}. cards_total={report.cards_total} "
        f"valid={report.cards_valid} failed={report.cards_failed} "
        f"violations={len(report.violations)}."
    )
    lines.append("")
    lines.append(
        "Re-author the cards listed below, then rerun "
        "`make validate-comparison REPORT=" + report.report + "`. "
        "Stop and escalate to the human after three iterations."
    )
    lines.append("")

    # Group by cluster for stable scanning.
    by_cluster: dict[str, list[str]] = defaultdict(list)
    for cid in by_card:
        cluster = card_by_id[cid].cluster if cid in card_by_id else "(unknown)"
        by_cluster[cluster].append(cid)

    for cluster in sorted(by_cluster):
        lines.append(f"## cluster: `{cluster}`")
        lines.append("")
        for card_id in sorted(by_cluster[cluster]):
            violations = by_card[card_id]
            codes = sorted({v.code for v in violations})
            lines.append(f"### card: `{card_id}`")
            lines.append(f"violation codes: {', '.join(codes)}")
            lines.append("")
            for v in violations:
                snippet = (v.snippet or "").replace("\n", " ").strip()
                if len(snippet) > 200:
                    snippet = snippet[:197] + "..."
                score = f" score={v.score:.3f}" if v.score is not None else ""
                lines.append(
                    f"- `{v.code}` at `{v.location}` (side={v.side}){score}: "
                    f"{v.detail}"
                )
                if snippet:
                    lines.append(f"  > {snippet}")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


# --------------------------------------------------------------------------- #
# Audit log                                                                    #
# --------------------------------------------------------------------------- #


def _utcnow_stamp() -> str:
    return _dt.datetime.now(_dt.UTC).strftime("%Y%m%dT%H%M%SZ")


def append_log(log_path: Path, messages: list[str]) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        for m in messages:
            handle.write(m.rstrip() + "\n")


# --------------------------------------------------------------------------- #
# Top-level orchestration                                                      #
# --------------------------------------------------------------------------- #


def run(
    report_name: str = "eu_vs_us2026",
    reports_dir: Path = DEFAULT_REPORTS_DIR,
    parsed_dir: Path = DEFAULT_PARSED_DIR,
    align_dir: Path = DEFAULT_ALIGN_DIR,
    bundle_dir: Path = DEFAULT_BUNDLE_DIR,
    threshold: float = DEFAULT_GROUNDING_THRESHOLD,
    timestamp: str | None = None,
) -> RunResult:
    """Run one iteration of the orchestration. See module docstring for flow."""
    report_dir = reports_dir / report_name
    report_dir.mkdir(parents=True, exist_ok=True)
    stamp = timestamp or _utcnow_stamp()
    log_path = report_dir / f"run_{stamp}.log"
    messages: list[str] = [f"=== {stamp} run report={report_name} ==="]

    # 1. Alignments.
    missing_align = check_alignments(align_dir)
    if missing_align:
        messages.append(
            "ERROR: missing Layer A alignments: "
            + ", ".join(missing_align)
            + ". Run `make align-eu-us2026`."
        )
        append_log(log_path, messages)
        return RunResult(
            outcome="infrastructure",
            exit_code=2,
            report=None,
            messages=messages,
            log_path=log_path,
            hints_path=None,
        )

    # 2. Bundles.
    regenerated, still_missing = ensure_bundles(bundle_dir, regenerate_missing=True)
    if regenerated:
        messages.append(
            "INFO: regenerated missing bundles: " + ", ".join(sorted(regenerated))
        )
    if still_missing:  # only possible if regenerate_missing=False
        messages.append(
            "ERROR: missing bundles: " + ", ".join(sorted(still_missing))
        )
        append_log(log_path, messages)
        return RunResult(
            outcome="infrastructure",
            exit_code=2,
            report=None,
            messages=messages,
            log_path=log_path,
            hints_path=None,
        )

    # 3. Cards file.
    cards_path, is_scratch = locate_cards_file(report_dir)
    if cards_path is None:
        messages.append(
            "HANDOFF: no cards file found at "
            f"{report_dir/'cards.jsonl'} or {report_dir/'.in_progress'/'cards.jsonl'}. "
            "Invoke the `frtb-comparison-writer` agent against "
            f"{bundle_dir}/*.json to author cards into the scratch path, then rerun this driver."
        )
        append_log(log_path, messages)
        return RunResult(
            outcome="no_cards",
            exit_code=2,
            report=None,
            messages=messages,
            log_path=log_path,
            hints_path=None,
        )
    messages.append(
        f"INFO: cards source = {cards_path} ({'scratch' if is_scratch else 'canonical'})"
    )

    # 4. Load + validate.
    try:
        cards = load_cards(cards_path)
    except ValueError as exc:
        messages.append(f"ERROR: {exc}")
        append_log(log_path, messages)
        return RunResult(
            outcome="infrastructure",
            exit_code=2,
            report=None,
            messages=messages,
            log_path=log_path,
            hints_path=None,
        )
    try:
        indexes = load_parsed_indexes(parsed_dir)
    except FileNotFoundError as exc:
        messages.append(f"ERROR: {exc}")
        append_log(log_path, messages)
        return RunResult(
            outcome="infrastructure",
            exit_code=2,
            report=None,
            messages=messages,
            log_path=log_path,
            hints_path=None,
        )

    report, valid, failed = validate_cards(
        cards, indexes, report_name=report_name, threshold=threshold
    )

    # Persist validator artefacts.
    write_jsonl_atomic(report_dir / "cards.valid.jsonl", valid)
    write_jsonl_atomic(report_dir / "cards.failed.jsonl", failed)
    (report_dir / "report.json").write_text(
        report.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )
    messages.append(
        f"INFO: validator: total={report.cards_total} valid={report.cards_valid} "
        f"failed={report.cards_failed} violations={len(report.violations)}"
    )

    # 5/6. Branch on outcome.
    hints_path: Path | None = None
    if report.cards_failed == 0:
        # Promote scratch → canonical if necessary.
        if is_scratch:
            canonical = report_dir / "cards.jsonl"
            shutil.move(str(cards_path), str(canonical))
            messages.append(f"INFO: promoted scratch cards to {canonical}")
        messages.append("OK: validation clean.")
        append_log(log_path, messages)
        return RunResult(
            outcome="clean",
            exit_code=0,
            report=report,
            messages=messages,
            log_path=log_path,
            hints_path=None,
        )

    hints_path = report_dir / "rewrite_hints.md"
    hints_path.write_text(render_rewrite_hints(report, failed), encoding="utf-8")
    messages.append(f"INFO: rewrite hints written to {hints_path}")
    # Surface per-card codes in the log for scanability.
    per_card: dict[str, set[str]] = defaultdict(set)
    for v in report.violations:
        per_card[v.card_id].add(v.code)
    for cid in sorted(per_card):
        messages.append(f"FAIL {cid}: " + ", ".join(sorted(per_card[cid])))
    messages.append(
        "HANDOFF: re-invoke `frtb-comparison-writer` with the failed cards above, "
        "then rerun this driver. Stop after 3 iterations."
    )
    append_log(log_path, messages)
    return RunResult(
        outcome="violations",
        exit_code=1,
        report=report,
        messages=messages,
        log_path=log_path,
        hints_path=hints_path,
    )
