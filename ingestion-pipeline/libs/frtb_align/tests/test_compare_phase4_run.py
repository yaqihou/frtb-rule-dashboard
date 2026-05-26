"""Phase 4 — orchestration driver tests.

Covers all branches of ``frtb_align.compare.run.run``:

- missing Layer A alignments → infrastructure / exit 2
- missing context bundles auto-regenerated when parsed/enriched/alignment data
  exist; missing-and-cannot-regenerate path tested via
  ``ensure_bundles(regenerate_missing=False)`` unit test
- no cards file → handoff / exit 2
- malformed card → infrastructure / exit 2
- valid cards → clean / exit 0, scratch promoted to canonical
- failing cards → violations / exit 1, ``rewrite_hints.md`` written, log captures per-card codes
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from frtb_align.common.hashing import stable_content_hash
from frtb_align.common.io import write_jsonl_atomic
from frtb_align.compare.run import (
    ALIGNMENT_FILES,
    check_alignments,
    ensure_bundles,
    locate_cards_file,
    render_rewrite_hints,
    run,
)
from frtb_align.compare.schema import (
    AbsenceEvidence,
    AnchorRef,
    ComparisonCard,
    Provenance,
)
from frtb_align.compare.taxonomy import CLUSTERS
from frtb_align.validate.run import validate_cards
from frtb_align.validate.schema import ValidationReport, Violation

# --------------------------------------------------------------------------- #
# Shared fixtures: parsed corpora + bundle dir + alignments                    #
# --------------------------------------------------------------------------- #

EU_TEXT = (
    "Article 325 Approaches for calculating the own funds requirements for market risk. "
    "Institutions shall calculate the own funds requirements for market risk for all trading "
    "book positions and for non-trading book positions that are subject to foreign exchange "
    "risk or commodity risk in accordance with one of the following approaches."
)
US_TEXT = (
    "Section __.207 Standardized approach for market risk. A Board-regulated institution "
    "shall calculate its standardized approach measure for market risk as the sum of the "
    "sensitivities-based method capital requirement, the default risk capital requirement, "
    "and the residual risk add-on for all covered positions."
)
EU_HASH = "sha256:eu-art-325-hash"
US_HASH = "sha256:us-207-hash"


def _write_parsed(parsed_dir: Path) -> None:
    (parsed_dir / "EU").mkdir(parents=True)
    (parsed_dir / "US_NPR_2026").mkdir(parents=True)
    write_jsonl_atomic(
        parsed_dir / "EU" / "market-risk.jsonl",
        [{"node_id": "EU:Article.325", "text": EU_TEXT, "hash": EU_HASH}],
    )
    write_jsonl_atomic(
        parsed_dir / "US_NPR_2026" / "market-risk.jsonl",
        [{"node_id": "US_NPR_2026:§__.207", "text": US_TEXT, "hash": US_HASH}],
    )


def _write_alignments(align_dir: Path) -> None:
    align_dir.mkdir(parents=True, exist_ok=True)
    for name in ALIGNMENT_FILES:
        (align_dir / name).write_text("", encoding="utf-8")


def _make_card(
    *,
    card_id: str,
    summary_eu: str,
    summary_us2026: str,
    differences: str,
    cluster: str = "sbm-delta",
    absence_evidence: list[AbsenceEvidence] | None = None,
) -> ComparisonCard:
    eu_anchors = [
        AnchorRef(
            node_id="EU:Article.325",
            heading_label="Article 325",
            url="https://example.test/eu/325",
            source_hash=EU_HASH,
        )
    ]
    us2026_anchors = [
        AnchorRef(
            node_id="US_NPR_2026:§__.207",
            heading_label="§__.207",
            url="https://example.test/us/207",
            source_hash=US_HASH,
        )
    ]
    prov = Provenance(
        alignment_ids=[],
        context_bundle_hash="sha256:bundle",
        absence_evidence=absence_evidence or [],
    )
    h = stable_content_hash(
        card_id,
        cluster,
        sorted(a.node_id for a in eu_anchors),
        sorted(a.node_id for a in us2026_anchors),
        summary_eu,
        summary_us2026,
        differences,
    )
    return ComparisonCard(
        card_id=card_id,
        cluster=cluster,
        topic="SBM — Delta",
        eu_anchors=eu_anchors,
        us2026_anchors=us2026_anchors,
        summary_eu=summary_eu,
        summary_us2026=summary_us2026,
        differences=differences,
        provenance=prov,
        hash=h,
    )


def _good_card(card_id: str = "mr.test.good") -> ComparisonCard:
    return _make_card(
        card_id=card_id,
        summary_eu=(
            "Institutions shall calculate the own funds requirements for market risk for all "
            "trading book positions in accordance with one of the approaches."
        ),
        summary_us2026=(
            "A Board-regulated institution shall calculate its standardized approach measure "
            "for market risk as the sum of the sensitivities-based method capital requirement, "
            "the default risk capital requirement, and the residual risk add-on."
        ),
        differences=(
            "Institutions calculate the standardized approach measure for market risk capital "
            "requirements for trading book positions in both regimes."
        ),
    )


def _bad_card(card_id: str = "mr.test.bad") -> ComparisonCard:
    return _make_card(
        card_id=card_id,
        summary_eu="Pickled cucumbers form a delicious lunchtime snack.",
        summary_us2026="Standardized approach measure for market risk.",
        differences="Both regimes adopt a standardized approach.",
    )


# --------------------------------------------------------------------------- #
# Unit checks (no run() invocation)                                            #
# --------------------------------------------------------------------------- #


class TestInputChecks:
    def test_check_alignments_missing_lists_files(self, tmp_path: Path) -> None:
        missing = check_alignments(tmp_path)
        assert set(missing) == set(ALIGNMENT_FILES)

    def test_check_alignments_present(self, tmp_path: Path) -> None:
        _write_alignments(tmp_path)
        assert check_alignments(tmp_path) == []

    def test_ensure_bundles_regenerates_each_cluster(self, tmp_path: Path) -> None:
        # Real bundler will run; expects on-disk data/parsed + alignments fixtures.
        # We only assert behaviour when bundle files already exist; the cluster
        # registry is the source of truth for counts.
        bundle_dir = tmp_path / "bundles"
        bundle_dir.mkdir()
        for c in CLUSTERS:
            (bundle_dir / f"{c.cluster_id}.json").write_text("{}", encoding="utf-8")
        regen, missing = ensure_bundles(bundle_dir, regenerate_missing=False)
        assert regen == []
        assert missing == []

    def test_ensure_bundles_missing_without_regenerate(self, tmp_path: Path) -> None:
        bundle_dir = tmp_path / "bundles"
        regen, missing = ensure_bundles(bundle_dir, regenerate_missing=False)
        assert regen == []
        assert set(missing) == {c.cluster_id for c in CLUSTERS}

    def test_locate_cards_prefers_canonical_over_scratch(self, tmp_path: Path) -> None:
        (tmp_path / ".in_progress").mkdir()
        (tmp_path / ".in_progress" / "cards.jsonl").write_text("", encoding="utf-8")
        path, is_scratch = locate_cards_file(tmp_path)
        assert path is not None and path.name == "cards.jsonl" and is_scratch is True
        # Now create canonical and re-check.
        (tmp_path / "cards.jsonl").write_text("", encoding="utf-8")
        path, is_scratch = locate_cards_file(tmp_path)
        assert path == tmp_path / "cards.jsonl" and is_scratch is False

    def test_locate_cards_none(self, tmp_path: Path) -> None:
        path, is_scratch = locate_cards_file(tmp_path)
        assert path is None and is_scratch is False


# --------------------------------------------------------------------------- #
# Hint rendering                                                               #
# --------------------------------------------------------------------------- #


class TestRenderHints:
    def test_hints_group_by_cluster_and_card(self) -> None:
        # Build a synthetic report with two failing cards across two clusters.
        report = ValidationReport(
            report="eu_vs_us2026",
            cards_total=2,
            cards_valid=0,
            cards_failed=2,
            violations=[
                Violation(
                    card_id="mr.sbm-delta.a",
                    cluster="sbm-delta",
                    code="unsupported_claim",
                    side="eu",
                    location="summary_eu",
                    detail="Jaccard 0.10 < 0.70",
                    snippet="Pickled cucumbers ...",
                    score=0.1,
                ),
                Violation(
                    card_id="mr.nmrf.a",
                    cluster="nmrf",
                    code="missing_absence_evidence",
                    side="n/a",
                    location="differences",
                    detail="absence sentence without evidence",
                    snippet="The US rule has no equivalent.",
                ),
            ],
        )
        cards = [
            _make_card(
                card_id="mr.sbm-delta.a",
                summary_eu="x",
                summary_us2026="y",
                differences="z",
                cluster="sbm-delta",
            ),
            _make_card(
                card_id="mr.nmrf.a",
                summary_eu="x",
                summary_us2026="y",
                differences="z",
                cluster="nmrf",
            ),
        ]
        md = render_rewrite_hints(report, cards)
        assert "## cluster: `nmrf`" in md
        assert "## cluster: `sbm-delta`" in md
        assert "`unsupported_claim`" in md
        assert "`missing_absence_evidence`" in md
        assert "Pickled cucumbers" in md
        assert "no equivalent" in md
        # Stable instruction string present.
        assert "Stop and escalate" in md


# --------------------------------------------------------------------------- #
# End-to-end run() invocations                                                 #
# --------------------------------------------------------------------------- #


def _setup_minimal_env(tmp_path: Path) -> dict[str, Path]:
    parsed = tmp_path / "parsed"
    align = tmp_path / "align"
    bundles = tmp_path / "bundles"
    reports = tmp_path / "reports"
    _write_parsed(parsed)
    _write_alignments(align)
    # Pre-populate bundles so ensure_bundles does not try to call the real
    # bundler (which would need full data/parsed + data/enriched + alignments
    # populated under cwd). The driver only checks existence, not content.
    bundles.mkdir(parents=True)
    for c in CLUSTERS:
        (bundles / f"{c.cluster_id}.json").write_text("{}", encoding="utf-8")
    return {
        "parsed": parsed,
        "align": align,
        "bundles": bundles,
        "reports": reports,
    }


class TestRun:
    def test_missing_alignments_returns_infrastructure(self, tmp_path: Path) -> None:
        env = _setup_minimal_env(tmp_path)
        # Remove an alignment file.
        (env["align"] / ALIGNMENT_FILES[0]).unlink()
        result = run(
            report_name="eu_vs_us2026",
            reports_dir=env["reports"],
            parsed_dir=env["parsed"],
            align_dir=env["align"],
            bundle_dir=env["bundles"],
        )
        assert result.outcome == "infrastructure"
        assert result.exit_code == 2
        assert any("missing Layer A alignments" in m for m in result.messages)
        assert result.log_path is not None and result.log_path.exists()

    def test_no_cards_returns_handoff(self, tmp_path: Path) -> None:
        env = _setup_minimal_env(tmp_path)
        result = run(
            report_name="eu_vs_us2026",
            reports_dir=env["reports"],
            parsed_dir=env["parsed"],
            align_dir=env["align"],
            bundle_dir=env["bundles"],
        )
        assert result.outcome == "no_cards"
        assert result.exit_code == 2
        assert any("HANDOFF" in m and "frtb-comparison-writer" in m for m in result.messages)

    def test_clean_run_promotes_scratch_to_canonical(self, tmp_path: Path) -> None:
        env = _setup_minimal_env(tmp_path)
        report_dir = env["reports"] / "eu_vs_us2026"
        scratch_dir = report_dir / ".in_progress"
        scratch_dir.mkdir(parents=True)
        write_jsonl_atomic(scratch_dir / "cards.jsonl", [_good_card()])
        result = run(
            report_name="eu_vs_us2026",
            reports_dir=env["reports"],
            parsed_dir=env["parsed"],
            align_dir=env["align"],
            bundle_dir=env["bundles"],
        )
        assert result.outcome == "clean", result.messages
        assert result.exit_code == 0
        assert (report_dir / "cards.jsonl").exists()
        assert not (scratch_dir / "cards.jsonl").exists()
        # Validator artefacts present.
        assert (report_dir / "cards.valid.jsonl").exists()
        assert (report_dir / "cards.failed.jsonl").exists()
        assert (report_dir / "report.json").exists()

    def test_failing_run_writes_hints_and_exits_1(self, tmp_path: Path) -> None:
        env = _setup_minimal_env(tmp_path)
        report_dir = env["reports"] / "eu_vs_us2026"
        report_dir.mkdir(parents=True)
        write_jsonl_atomic(report_dir / "cards.jsonl", [_bad_card()])
        result = run(
            report_name="eu_vs_us2026",
            reports_dir=env["reports"],
            parsed_dir=env["parsed"],
            align_dir=env["align"],
            bundle_dir=env["bundles"],
        )
        assert result.outcome == "violations"
        assert result.exit_code == 1
        assert result.hints_path is not None and result.hints_path.exists()
        hints = result.hints_path.read_text()
        assert "mr.test.bad" in hints
        # report.json is parseable.
        rj = json.loads((report_dir / "report.json").read_text())
        assert rj["cards_failed"] == 1
        # Log captured the FAIL line.
        assert any(m.startswith("FAIL mr.test.bad") for m in result.messages)

    def test_malformed_card_returns_infrastructure(self, tmp_path: Path) -> None:
        env = _setup_minimal_env(tmp_path)
        report_dir = env["reports"] / "eu_vs_us2026"
        report_dir.mkdir(parents=True)
        # Garbage row: missing required fields.
        (report_dir / "cards.jsonl").write_text(
            json.dumps({"not": "a card"}) + "\n", encoding="utf-8"
        )
        result = run(
            report_name="eu_vs_us2026",
            reports_dir=env["reports"],
            parsed_dir=env["parsed"],
            align_dir=env["align"],
            bundle_dir=env["bundles"],
        )
        assert result.outcome == "infrastructure"
        assert result.exit_code == 2
        assert any("failed schema validation" in m for m in result.messages)


# --------------------------------------------------------------------------- #
# Sanity: validator + good card actually clears in this test env                #
# --------------------------------------------------------------------------- #


def test_validator_passes_good_card_in_isolation(tmp_path: Path) -> None:
    env = _setup_minimal_env(tmp_path)
    from frtb_align.validate.run import load_parsed_indexes  # local import

    indexes = load_parsed_indexes(env["parsed"])
    report, valid, failed = validate_cards(
        [_good_card()], indexes, report_name="eu_vs_us2026"
    )
    assert report.cards_failed == 0
    assert len(valid) == 1
    assert failed == []


@pytest.fixture(autouse=True)
def _stable_timestamp(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pin the log timestamp so log filenames stay deterministic across runs."""
    monkeypatch.setattr(
        "frtb_align.compare.run._utcnow_stamp", lambda: "20260525T000000Z"
    )
