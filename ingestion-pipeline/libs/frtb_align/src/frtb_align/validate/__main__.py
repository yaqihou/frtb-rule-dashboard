"""CLI for the validate stage.

Usage:

    uv run python -m frtb_align.validate --report eu_vs_us2026

Reads ``reports/<report>/cards.jsonl`` (or its in-progress scratch counterpart)
and writes ``cards.valid.jsonl``, ``cards.failed.jsonl``, and ``report.json``
into ``reports/<report>/``. Exit codes:

- 0 — clean (all cards valid)
- 1 — one or more cards failed
- 2 — infrastructure error (missing parsed corpus, malformed cards, etc.)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click
from pydantic import ValidationError

from frtb_align.common.io import read_jsonl, write_jsonl_atomic
from frtb_align.compare.schema import ComparisonCard
from frtb_align.validate.run import (
    DEFAULT_GROUNDING_THRESHOLD,
    DEFAULT_PARSED_DIR,
    load_parsed_indexes,
    validate_cards,
)

DEFAULT_REPORTS_DIR = Path("reports")


@click.command()
@click.option("--report", "report_name", default="eu_vs_us2026", show_default=True)
@click.option(
    "--cards",
    "cards_path",
    type=click.Path(path_type=Path),
    default=None,
    help="Path to cards.jsonl (defaults to reports/<report>/cards.jsonl with scratch fallback).",
)
@click.option(
    "--reports-dir",
    type=click.Path(path_type=Path),
    default=DEFAULT_REPORTS_DIR,
    show_default=True,
)
@click.option(
    "--parsed-dir",
    type=click.Path(path_type=Path),
    default=DEFAULT_PARSED_DIR,
    show_default=True,
)
@click.option(
    "--threshold",
    type=float,
    default=DEFAULT_GROUNDING_THRESHOLD,
    show_default=True,
    help="Sentence-recall threshold for grounding check.",
)
def cli(
    report_name: str,
    cards_path: Path | None,
    reports_dir: Path,
    parsed_dir: Path,
    threshold: float,
) -> None:
    out_dir = reports_dir / report_name
    out_dir.mkdir(parents=True, exist_ok=True)

    # Resolve the cards file.
    if cards_path is None:
        final = out_dir / "cards.jsonl"
        scratch = out_dir / ".in_progress" / "cards.jsonl"
        if final.exists():
            cards_path = final
        elif scratch.exists():
            cards_path = scratch
        else:
            click.echo(
                f"ERROR: no cards file found at {final} or {scratch}",
                err=True,
            )
            sys.exit(2)
    elif not cards_path.exists():
        click.echo(f"ERROR: cards file not found: {cards_path}", err=True)
        sys.exit(2)

    # Load cards.
    cards: list[ComparisonCard] = []
    try:
        for i, row in enumerate(read_jsonl(cards_path)):
            try:
                cards.append(ComparisonCard.model_validate(row))
            except ValidationError as e:
                click.echo(
                    f"ERROR: card #{i} in {cards_path} failed schema validation: {e}",
                    err=True,
                )
                sys.exit(2)
    except OSError as e:
        click.echo(f"ERROR: failed to read {cards_path}: {e}", err=True)
        sys.exit(2)

    # Load parsed indexes.
    try:
        indexes = load_parsed_indexes(parsed_dir)
    except FileNotFoundError as e:
        click.echo(f"ERROR: {e}", err=True)
        sys.exit(2)

    report, valid, failed = validate_cards(
        cards, indexes, report_name=report_name, threshold=threshold
    )

    # Write outputs atomically.
    write_jsonl_atomic(out_dir / "cards.valid.jsonl", valid)
    write_jsonl_atomic(out_dir / "cards.failed.jsonl", failed)
    (out_dir / "report.json").write_text(
        json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )

    # Console summary.
    click.echo(
        f"{report_name}: cards_total={report.cards_total} "
        f"valid={report.cards_valid} failed={report.cards_failed} "
        f"violations={len(report.violations)}"
    )
    if report.cards_failed:
        # Print violation codes grouped by card for quick triage.
        per_card: dict[str, list[str]] = {}
        for v in report.violations:
            per_card.setdefault(v.card_id, []).append(v.code)
        for cid, codes in sorted(per_card.items()):
            click.echo(f"  {cid}: {', '.join(sorted(set(codes)))}")
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    cli()
