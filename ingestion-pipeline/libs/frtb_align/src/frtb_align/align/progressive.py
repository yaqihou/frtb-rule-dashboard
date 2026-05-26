from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import click

from frtb_align.common.hashing import stable_content_hash
from frtb_align.common.io import read_jsonl, read_yaml_config, write_jsonl_atomic
from frtb_align.common.logging import configure_logging, stage_timer
from frtb_align.common.schema import (
    AlignmentUnit,
    CoverageReport,
    Node,
    PairwiseAlignment,
    Scope,
)

STAGE_VERSION = "align.progressive.v1"
ALL_DOCS = ["EU", "US_NPR_2026", "US_NPR_2023", "BCBS"]
PAIRWISE_PAIRS = [
    ("EU", "US_NPR_2026"),
    ("EU", "US_NPR_2023"),
    ("EU", "BCBS"),
    ("US_NPR_2026", "US_NPR_2023"),
    ("US_NPR_2026", "BCBS"),
    ("US_NPR_2023", "BCBS"),
]


@click.group()
def main() -> None:
    pass


@main.command()
@click.option("--doc", "doc_id", multiple=True)
def build_units(doc_id: tuple[str, ...]) -> None:
    run_id = configure_logging()
    config = read_yaml_config(Path("ingestion-pipeline/libs/frtb_align/config/pipeline.yaml"))
    paths = config["paths"]
    parsed_dir = Path(str(paths["parsed_dir"]))
    output_dir = Path(str(paths["alignments_dir"])) / "progressive" / "units"
    docs = list(doc_id) if doc_id else ALL_DOCS
    with stage_timer("build_units", run_id=run_id):
        for doc in docs:
            units = build_units_for_doc(parsed_dir, doc)
            output_dir.mkdir(parents=True, exist_ok=True)
            write_jsonl_atomic(output_dir / f"{doc}.jsonl", units)
            click.echo(f"{doc}: {len(units)} units")


@main.command(name="coverage")
@click.argument("pair_key")
def coverage_cmd(pair_key: str) -> None:
    config = read_yaml_config(Path("ingestion-pipeline/libs/frtb_align/config/pipeline.yaml"))
    paths = config["paths"]
    parsed_dir = Path(str(paths["parsed_dir"]))
    align_dir = Path(str(paths["alignments_dir"])) / "progressive"
    report = validate_coverage(parsed_dir, align_dir, pair_key)
    click.echo(json.dumps(report.model_dump(mode="json"), indent=2, sort_keys=True))


@main.command(name="coverage-all")
def coverage_all_cmd() -> None:
    config = read_yaml_config(Path("ingestion-pipeline/libs/frtb_align/config/pipeline.yaml"))
    paths = config["paths"]
    parsed_dir = Path(str(paths["parsed_dir"]))
    align_dir = Path(str(paths["alignments_dir"])) / "progressive"
    coverage_dir = align_dir / "coverage"
    coverage_dir.mkdir(parents=True, exist_ok=True)
    for doc_a, doc_b in PAIRWISE_PAIRS:
        pk = pair_key(doc_a, doc_b)
        report = validate_coverage(parsed_dir, align_dir, pk)
        (coverage_dir / f"{pk}.coverage.json").write_text(
            json.dumps(report.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        status = "PASS" if report.valid else "FAIL"
        click.echo(f"{pk}: {status} cov_a={report.coverage_a:.1%} cov_b={report.coverage_b:.1%}")


def pair_key(doc_a: str, doc_b: str) -> str:
    return f"{doc_a}__{doc_b}"


def build_units_for_doc(parsed_dir: Path, doc_id: str) -> list[AlignmentUnit]:
    scope_file = parsed_dir / doc_id / "market-risk.jsonl"
    if not scope_file.exists():
        click.echo(f"WARNING: no market-risk.jsonl for {doc_id}", err=True)
        return []
    nodes: list[dict[str, Any]] = []
    for row in read_jsonl(scope_file):
        nodes.append(Node.model_validate(row).model_dump(mode="json"))
    sections = [n for n in nodes if n["node_kind"] == "section"]
    if not sections:
        click.echo(f"WARNING: no section nodes for {doc_id}", err=True)
        return []
    children: dict[str, list[dict[str, Any]]] = {s["node_id"]: [] for s in sections}
    non_section_nodes = [n for n in nodes if n["node_kind"] != "section"]
    has_parentage = any(n.get("parent_node_id") for n in non_section_nodes)
    if has_parentage:
        for n in non_section_nodes:
            parent = n.get("parent_node_id")
            if parent and parent in children:
                children[parent].append(n)
    else:
        section_indices = {i: n for i, n in enumerate(nodes) if n["node_kind"] == "section"}
        sec_positions = sorted(section_indices.keys())
        for idx, n in enumerate(nodes):
            if n["node_kind"] == "section":
                continue
            owner = _find_owning_section(idx, sec_positions, section_indices)
            if owner:
                children[owner].append(n)
    units: list[AlignmentUnit] = []
    for section in sections:
        sid = section["node_id"]
        descendant_ids = [sid] + [c["node_id"] for c in children[sid]]
        descendant_hashes = [section["hash"]] + [c["hash"] for c in children[sid]]
        descendant_urls = [section["source"]["url"]] + [c["source"]["url"] for c in children[sid]]
        all_texts = [section["text"]] + [c["text"] for c in children[sid] if c["text"]]
        excerpt = " ".join(all_texts)[:500]
        unit = AlignmentUnit(
            unit_id=f"{doc_id}:unit:{sid.split(':')[-1]}",
            doc_id=doc_id,
            scope=Scope.MARKET_RISK,
            granularity="section",
            heading_label=section.get("heading_label"),
            heading=section.get("heading"),
            node_ids=descendant_ids,
            source_hashes=descendant_hashes,
            source_urls=descendant_urls,
            text_excerpt=excerpt,
            hash=stable_content_hash(*descendant_ids),
        )
        units.append(unit)
    return units


def _find_owning_section(
    node_idx: int,
    sec_positions: list[int],
    section_indices: dict[int, dict[str, Any]],
) -> str | None:
    import bisect

    pos = bisect.bisect_right(sec_positions, node_idx) - 1
    if pos >= 0:
        return section_indices[sec_positions[pos]]["node_id"]
    return None


def validate_coverage(
    parsed_dir: Path, align_dir: Path, pk: str
) -> CoverageReport:
    parts = pk.split("__")
    if len(parts) != 2:
        return CoverageReport(
            pair_key=pk,
            doc_a="?",
            doc_b="?",
            total_nodes_a=0,
            total_nodes_b=0,
            covered_nodes_a=0,
            covered_nodes_b=0,
            unmatched_nodes_a=[],
            unmatched_nodes_b=[],
            coverage_a=0.0,
            coverage_b=0.0,
            valid=False,
            errors=[f"invalid pair_key: {pk}"],
        )
    doc_a, doc_b = parts
    errors: list[str] = []

    all_node_ids_a = _load_node_ids(parsed_dir, doc_a)
    all_node_ids_b = _load_node_ids(parsed_dir, doc_b)
    if not all_node_ids_a:
        errors.append(f"no market-risk nodes for {doc_a}")
    if not all_node_ids_b:
        errors.append(f"no market-risk nodes for {doc_b}")

    covered_a: set[str] = set()
    covered_b: set[str] = set()

    units_a = _load_units(align_dir, doc_a)
    units_b = _load_units(align_dir, doc_b)

    unit_node_ids_a: set[str] = set()
    for u in units_a:
        unit_node_ids_a.update(u["node_ids"])
    unit_node_ids_b: set[str] = set()
    for u in units_b:
        unit_node_ids_b.update(u["node_ids"])

    missing_from_units_a = all_node_ids_a - unit_node_ids_a
    if missing_from_units_a:
        errors.append(
            f"{len(missing_from_units_a)} parsed nodes from {doc_a} not in any unit"
        )
    missing_from_units_b = all_node_ids_b - unit_node_ids_b
    if missing_from_units_b:
        errors.append(
            f"{len(missing_from_units_b)} parsed nodes from {doc_b} not in any unit"
        )

    alignment_file = align_dir / "pairwise" / f"{pk}.jsonl"
    if alignment_file.exists():
        for row in read_jsonl(alignment_file):
            rec = PairwiseAlignment.model_validate(row)
            for member in rec.members:
                if member.doc_id == doc_a:
                    for uid in member.unit_ids:
                        unit = _unit_by_id(units_a, uid)
                        if unit:
                            covered_a.update(unit["node_ids"])
                elif member.doc_id == doc_b:
                    for uid in member.unit_ids:
                        unit = _unit_by_id(units_b, uid)
                        if unit:
                            covered_b.update(unit["node_ids"])

    unmatched_file = align_dir / "pairwise" / f"{pk}.unmatched.jsonl"
    if unmatched_file.exists():
        for row in read_jsonl(unmatched_file):
            doc_id = row.get("doc_id", "")
            uid = row.get("unit_id", "")
            if doc_id == doc_a:
                unit = _unit_by_id(units_a, uid)
                if unit:
                    covered_a.update(unit["node_ids"])
            elif doc_id == doc_b:
                unit = _unit_by_id(units_b, uid)
                if unit:
                    covered_b.update(unit["node_ids"])

    unmatched_a = sorted(all_node_ids_a - covered_a)
    unmatched_b = sorted(all_node_ids_b - covered_b)

    cov_a = len(covered_a) / len(all_node_ids_a) if all_node_ids_a else 0.0
    cov_b = len(covered_b) / len(all_node_ids_b) if all_node_ids_b else 0.0

    valid = len(errors) == 0
    return CoverageReport(
        pair_key=pk,
        doc_a=doc_a,
        doc_b=doc_b,
        total_nodes_a=len(all_node_ids_a),
        total_nodes_b=len(all_node_ids_b),
        covered_nodes_a=len(covered_a),
        covered_nodes_b=len(covered_b),
        unmatched_nodes_a=unmatched_a,
        unmatched_nodes_b=unmatched_b,
        coverage_a=round(cov_a, 4),
        coverage_b=round(cov_b, 4),
        valid=valid,
        errors=errors,
    )


def _load_node_ids(parsed_dir: Path, doc_id: str) -> set[str]:
    scope_file = parsed_dir / doc_id / "market-risk.jsonl"
    if not scope_file.exists():
        return set()
    return {row["node_id"] for row in read_jsonl(scope_file)}


def _load_units(align_dir: Path, doc_id: str) -> list[dict[str, Any]]:
    units_file = align_dir / "units" / f"{doc_id}.jsonl"
    if not units_file.exists():
        return []
    return list(read_jsonl(units_file))


def _unit_by_id(units: list[dict[str, Any]], unit_id: str) -> dict[str, Any] | None:
    for u in units:
        if u["unit_id"] == unit_id:
            return u
    return None


if __name__ == "__main__":
    main()
