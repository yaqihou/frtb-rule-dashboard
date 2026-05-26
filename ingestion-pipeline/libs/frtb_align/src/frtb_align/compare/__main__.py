"""CLI for the compare stage.

Subcommands:

- ``context --cluster <id>`` — write a per-cluster context bundle JSON for the
  comparison writer agent.
- ``context --all`` — write bundles for every registered cluster.
- ``list-clusters`` — print the registry.
- ``run --report eu_vs_us2026`` — orchestration driver (Phase 4): checks
  alignments + bundles, runs the validator, writes rewrite hints. Does not
  invoke any agent.
- ``render --report eu_vs_us2026`` — Phase 5 renderer: loads validated cards
  and emits ``market_risk_comparison.{md,html}`` + ``appendix_section_pairs.md``.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from frtb_align.compare.context import build_bundle, write_bundle
from frtb_align.compare.render import (
    DEFAULT_ALIGN_DIR as RENDER_DEFAULT_ALIGN_DIR,
)
from frtb_align.compare.render import (
    DEFAULT_PARSED_DIR as RENDER_DEFAULT_PARSED_DIR,
)
from frtb_align.compare.render import (
    DEFAULT_REPORTS_DIR as RENDER_DEFAULT_REPORTS_DIR,
)
from frtb_align.compare.render import (
    render_report,
)
from frtb_align.compare.run import (
    DEFAULT_ALIGN_DIR,
    DEFAULT_BUNDLE_DIR,
    DEFAULT_REPORTS_DIR,
)
from frtb_align.compare.run import (
    run as run_orchestration,
)
from frtb_align.compare.taxonomy import CLUSTERS
from frtb_align.validate.run import DEFAULT_GROUNDING_THRESHOLD, DEFAULT_PARSED_DIR

CONTEXT_BUNDLE_DIR = Path("data/compare/eu_vs_us2026/context")


@click.group()
def cli() -> None:
    """frtb_align.compare CLI."""


@cli.command()
@click.option("--cluster", "cluster_id", default=None)
@click.option("--all", "do_all", is_flag=True, default=False)
@click.option(
    "--output-dir",
    type=click.Path(path_type=Path),
    default=CONTEXT_BUNDLE_DIR,
    show_default=True,
)
@click.option(
    "--stdout",
    is_flag=True,
    default=False,
    help="Print one bundle to stdout (requires --cluster).",
)
def context(cluster_id: str | None, do_all: bool, output_dir: Path, stdout: bool) -> None:
    if not cluster_id and not do_all:
        raise click.ClickException("provide --cluster <id> or --all")
    if stdout and (do_all or not cluster_id):
        raise click.ClickException("--stdout requires a single --cluster")
    if stdout and cluster_id:
        bundle = build_bundle(cluster_id)
        click.echo(json.dumps(bundle, ensure_ascii=False, indent=2, sort_keys=True))
        return
    if do_all:
        targets = [c.cluster_id for c in CLUSTERS]
    else:
        assert cluster_id is not None
        targets = [cluster_id]
    written: list[str] = []
    for cid in targets:
        path = output_dir / f"{cid}.json"
        write_bundle(cid, path)
        written.append(str(path))
    click.echo(f"wrote {len(written)} bundle(s):")
    for line in written:
        click.echo(f"  {line}")


@cli.command("list-clusters")
def list_clusters() -> None:
    for c in CLUSTERS:
        click.echo(f"{c.cluster_id:30s} {c.name}")


@cli.command("run")
@click.option("--report", "report_name", default="eu_vs_us2026", show_default=True)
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
    "--align-dir",
    type=click.Path(path_type=Path),
    default=DEFAULT_ALIGN_DIR,
    show_default=True,
)
@click.option(
    "--bundle-dir",
    type=click.Path(path_type=Path),
    default=DEFAULT_BUNDLE_DIR,
    show_default=True,
)
@click.option(
    "--threshold",
    type=float,
    default=DEFAULT_GROUNDING_THRESHOLD,
    show_default=True,
)
def run_cmd(
    report_name: str,
    reports_dir: Path,
    parsed_dir: Path,
    align_dir: Path,
    bundle_dir: Path,
    threshold: float,
) -> None:
    """Orchestration driver: validates inputs, runs validator, writes hints."""
    result = run_orchestration(
        report_name=report_name,
        reports_dir=reports_dir,
        parsed_dir=parsed_dir,
        align_dir=align_dir,
        bundle_dir=bundle_dir,
        threshold=threshold,
    )
    for msg in result.messages:
        click.echo(msg)
    sys.exit(result.exit_code)


@cli.command("render")
@click.option("--report", "report_name", default="eu_vs_us2026", show_default=True)
@click.option(
    "--reports-dir",
    type=click.Path(path_type=Path),
    default=RENDER_DEFAULT_REPORTS_DIR,
    show_default=True,
)
@click.option(
    "--parsed-dir",
    type=click.Path(path_type=Path),
    default=RENDER_DEFAULT_PARSED_DIR,
    show_default=True,
)
@click.option(
    "--align-dir",
    type=click.Path(path_type=Path),
    default=RENDER_DEFAULT_ALIGN_DIR,
    show_default=True,
)
def render_cmd(
    report_name: str,
    reports_dir: Path,
    parsed_dir: Path,
    align_dir: Path,
) -> None:
    """Render validated cards to md/html + appendix table."""
    result = render_report(
        report_name=report_name,
        reports_dir=reports_dir,
        parsed_dir=parsed_dir,
        align_dir=align_dir,
    )
    click.echo(f"wrote {result.markdown_path} ({result.card_count} cards)")
    click.echo(f"wrote {result.html_path}")
    click.echo(f"wrote {result.appendix_path} ({result.pair_count} pairs)")


if __name__ == "__main__":
    cli()
