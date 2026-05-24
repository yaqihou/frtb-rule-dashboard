"""Deterministic lexical enrichment stage.

This module is intentionally LEXICAL AND HARDCODED ONLY. It does not call any
LLM, does not maintain any prompt or model identifier, and does not use any
remote API. All enrichment outputs (`text_summary`, `keywords`, `obligations`,
`definitions`) are computed by the pure-Python helpers in
`frtb_align.common.text`. Output is fully reproducible from parsed inputs
alone.

LLM-powered enrichment of these outputs is performed OUTSIDE this package, by
an OpenCode agent operating per `.opencode/agent/frtb-pipeline-orchestrator.md`
and the `frtb-ingestion-pipeline` skill. That agent reads the records this
stage produces and writes side-car JSONL files under
`data/enriched/<DOC>/semantic_enrichment.jsonl`. Nothing in this package
should ever be modified to perform LLM inference itself.

The "semantic" content of the output (the meanings carried by the lexical
keyword and obligation lists) reflects the semantic structure of the JSONL
schema designed by humans + LLM together. The values are computed
deterministically; only the *shape* of those values was a semantic decision.
"""

from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import click

from frtb_align.common.hashing import stable_content_hash
from frtb_align.common.io import read_jsonl, read_yaml_config, write_jsonl_atomic
from frtb_align.common.logging import configure_logging, stage_timer
from frtb_align.common.schema import EnrichedNode, Node
from frtb_align.common.text import (
    definition_terms,
    keyword_list,
    obligation_sentences,
    summarize_text,
)

STAGE_VERSION = "enrich.lexical.v1"


@click.command()
@click.option("--doc", "doc_id", required=False)
def main(doc_id: str | None = None) -> None:
    run_id = configure_logging()
    config = read_yaml_config(Path("config/pipeline.yaml"))
    paths = config["paths"]
    if not isinstance(paths, dict):
        raise TypeError("paths config must be a mapping")
    parsed_root = Path(str(paths["parsed_dir"]))
    enriched_root = Path(str(paths["enriched_dir"]))
    docs = [doc_id] if doc_id else sorted(
        path.name for path in parsed_root.iterdir() if path.is_dir()
    )
    for doc in docs:
        with stage_timer("enrich", run_id=run_id, doc_id=doc):
            counts = enrich_doc(doc, parsed_root / doc, enriched_root / doc)
        click.echo(f"enriched {doc}: {counts}")


def enrich_doc(doc_id: str, parsed_dir: Path, output_dir: Path) -> dict[str, int]:
    if not parsed_dir.exists():
        raise click.ClickException(f"parsed doc not found: {parsed_dir}")
    counts: Counter[str] = Counter()

    for jsonl_path in sorted(parsed_dir.glob("*.jsonl")):
        scope = jsonl_path.stem
        enriched: list[EnrichedNode] = []
        for row in read_jsonl(jsonl_path):
            node = Node.model_validate(row)
            enriched.append(enrich_node(node))
            counts[scope] += 1
        write_jsonl_atomic(output_dir / f"{scope}.jsonl", enriched)

    index = {
        "doc_id": doc_id,
        "scope_counts": dict(sorted(counts.items())),
        "stage_version": STAGE_VERSION,
        "generated_at": datetime.now(UTC).isoformat(),
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return dict(sorted(counts.items()))


def enrich_node(node: Node) -> EnrichedNode:
    """Compute lexical enrichment for one parsed node.

    Pure function: same parsed node always yields the same enriched record.
    No LLM, no network, no cache.
    """
    payload = _lexical_enrichment(_node_text(node))
    return EnrichedNode(
        doc_id=node.doc_id,
        scope=node.scope,
        node_id=node.node_id,
        node_kind=node.node_kind,
        heading=node.heading,
        text_summary=payload["text_summary"],
        keywords=payload["keywords"],
        obligations=payload["obligations"],
        definitions=payload["definitions"],
        source_hash=node.hash,
        hash=stable_content_hash(payload, node.hash, STAGE_VERSION),
    )


def _lexical_enrichment(text: str) -> dict[str, Any]:
    return {
        "text_summary": summarize_text(text),
        "keywords": keyword_list(text),
        "obligations": obligation_sentences(text),
        "definitions": definition_terms(text),
    }


def _node_text(node: Node) -> str:
    formula_text = " ".join(formula.gid or formula.content or "" for formula in node.formulas)
    table_text = " ".join(table.markdown for table in node.tables)
    return " ".join(
        part for part in [node.heading or "", node.text, formula_text, table_text] if part
    )


if __name__ == "__main__":
    main()
