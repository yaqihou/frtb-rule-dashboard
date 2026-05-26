"""Cross-doc dictionary merge (Phase 5).

Reads ``data/dictionary/<DOC>/terms.jsonl`` for every doc with a Stage B
output and emits a merged dictionary under ``data/dictionary/cross_doc/``
keyed by ``term_id`` (SHA256 of ``f"{canonical_lower}|{category}"``).

This stage is deterministic, pure-Python; it does not call an LLM. It
relies on the convention that matching ``(canonical_term, category)``
across docs collapses to the same ``term_id`` (Phase 4 hash rule).
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import click

from frtb_align.common.io import read_yaml_config
from frtb_align.common.logging import configure_logging, stage_timer


@click.command()
@click.option("--config", "config_path", type=click.Path(exists=True, path_type=Path),
              default=Path("ingestion-pipeline/libs/frtb_align/config/pipeline.yaml"))
def main(config_path: Path) -> None:
    run_id = configure_logging()
    config = read_yaml_config(config_path)
    paths = config["paths"]
    if not isinstance(paths, dict):
        raise TypeError("paths config must be a mapping")
    dictionary_dir = Path(str(paths["dictionary_dir"]))
    with stage_timer("dictionary-merge", run_id=run_id):
        out_dir = build_cross_doc(dictionary_dir)
    click.echo(f"cross_doc dictionary written: {out_dir}")


def build_cross_doc(dictionary_dir: Path) -> Path:
    out_dir = dictionary_dir / "cross_doc"
    out_dir.mkdir(parents=True, exist_ok=True)

    per_doc_terms: dict[str, list[dict[str, Any]]] = {}
    for doc_dir in sorted(p for p in dictionary_dir.iterdir() if p.is_dir()):
        if doc_dir.name == "cross_doc":
            continue
        terms_path = doc_dir / "terms.jsonl"
        if not terms_path.exists():
            continue
        per_doc_terms[doc_dir.name] = [
            json.loads(line) for line in terms_path.read_text(encoding="utf-8").splitlines() if line
        ]

    groups: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    for doc, terms in per_doc_terms.items():
        for term in terms:
            groups[term["term_id"]].append((doc, term))

    merged: list[dict[str, Any]] = []
    for term_id, members in groups.items():
        merged.append(_merge_group(term_id, members))

    merged.sort(key=lambda t: (t["canonical_term"].lower(), t["category"]))
    (out_dir / "terms.jsonl").write_text(
        "".join(json.dumps(t) + "\n" for t in merged), encoding="utf-8"
    )

    coverage = {
        doc: {
            "terms_in_doc": len(terms),
            "shared_with_other_docs": sum(
                1 for t in terms if len(groups[t["term_id"]]) > 1
            ),
        }
        for doc, terms in per_doc_terms.items()
    }
    by_category = dict(sorted(Counter(t["category"] for t in merged).items()))
    by_review_status = dict(sorted(Counter(t["review_status"] for t in merged).items()))
    by_doc_count = dict(sorted(Counter(len(t["docs"]) for t in merged).items()))

    index = {
        "terms_total": len(merged),
        "by_category": by_category,
        "by_review_status": by_review_status,
        "by_doc_count": {str(k): v for k, v in by_doc_count.items()},
        "per_doc_coverage": coverage,
        "stage_version": "dictionary.merge.v1",
        "generated_at": datetime.now(UTC).isoformat(),
    }
    (out_dir / "terms_index.json").write_text(
        json.dumps(index, indent=2), encoding="utf-8"
    )
    return out_dir


def _merge_group(term_id: str, members: list[tuple[str, dict[str, Any]]]) -> dict[str, Any]:
    docs = sorted({doc for doc, _ in members})
    canonical_terms = {t["canonical_term"] for _, t in members}
    categories = {t["category"] for _, t in members}
    if len(categories) != 1:
        raise ValueError(f"category conflict for term_id={term_id}: {categories}")
    canonical = sorted(
        canonical_terms,
        key=lambda c: (-sum(1 for _, t in members if t["canonical_term"] == c), c),
    )[0]

    aliases: set[str] = set()
    for _, t in members:
        aliases.update(t.get("aliases", []))
        # any non-canonical canonical_term variant becomes an alias
        if t["canonical_term"] != canonical:
            aliases.add(t["canonical_term"])
    aliases.discard(canonical)

    per_doc_definitions = {doc: t["definition"] for doc, t in members}
    # primary definition: highest-confidence member; ties → lexicographic doc id
    primary_doc, primary_term = max(members, key=lambda dt: (dt[1]["confidence"], dt[0]))
    definition = primary_term["definition"]

    confidence = max(t["confidence"] for _, t in members)
    review_status = (
        "needs_review"
        if any(t["review_status"] != "auto" for _, t in members) or len(canonical_terms) > 1
        else "auto"
    )

    source_candidate_ids: list[str] = []
    source_quotes: list[dict[str, Any]] = []
    for _, t in members:
        source_candidate_ids.extend(t.get("source_candidate_ids", []))
        source_quotes.extend(t.get("source_quotes", []))

    return {
        "term_id": term_id,
        "canonical_term": canonical,
        "aliases": sorted(aliases),
        "definition": definition,
        "category": next(iter(categories)),
        "docs": docs,
        "per_doc_definitions": per_doc_definitions,
        "source_candidate_ids": source_candidate_ids,
        "source_quotes": source_quotes,
        "confidence": confidence,
        "review_status": review_status,
        "primary_definition_doc": primary_doc,
        "stage_version": "dictionary.merge.v1",
    }


if __name__ == "__main__":
    main()
