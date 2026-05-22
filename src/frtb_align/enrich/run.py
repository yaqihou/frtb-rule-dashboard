from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import click

from frtb_align.common.hashing import stable_content_hash
from frtb_align.common.io import read_jsonl, read_yaml_config, write_jsonl_atomic
from frtb_align.common.llm import CachedJsonClient
from frtb_align.common.logging import configure_logging, stage_timer
from frtb_align.common.schema import EnrichedNode, Node, NodeKind
from frtb_align.common.text import (
    definition_terms,
    keyword_list,
    obligation_sentences,
    summarize_text,
)

STAGE_VERSION = "enrich.heuristic.v1"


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
            counts = enrich_doc(doc, parsed_root / doc, enriched_root / doc, config)
        click.echo(f"enriched {doc}: {counts}")


def enrich_doc(
    doc_id: str, parsed_dir: Path, output_dir: Path, config: dict[str, Any]
) -> dict[str, int]:
    if not parsed_dir.exists():
        raise click.ClickException(f"parsed doc not found: {parsed_dir}")
    client = CachedJsonClient(Path("data/.cache/llm"))
    counts: Counter[str] = Counter()
    cache_hits = 0
    cache_total = 0

    for jsonl_path in sorted(parsed_dir.glob("*.jsonl")):
        scope = jsonl_path.stem
        enriched: list[EnrichedNode] = []
        for row in read_jsonl(jsonl_path):
            node = Node.model_validate(row)
            item, was_cache_hit = enrich_node(node, config, client)
            enriched.append(item)
            counts[scope] += 1
            cache_hits += int(was_cache_hit)
            cache_total += 1
        write_jsonl_atomic(output_dir / f"{scope}.jsonl", enriched)

    index = {
        "doc_id": doc_id,
        "scope_counts": dict(sorted(counts.items())),
        "stage_version": STAGE_VERSION,
        "cache_hits": cache_hits,
        "cache_total": cache_total,
        "cache_hit_rate": round(cache_hits / cache_total, 4) if cache_total else 0.0,
        "generated_at": datetime.now(UTC).isoformat(),
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return dict(sorted(counts.items()))


def enrich_node(
    node: Node, config: dict[str, Any], client: CachedJsonClient
) -> tuple[EnrichedNode, bool]:
    prompt_name = "summarize_section" if node.node_kind == NodeKind.SECTION else "summarize_clause"
    prompt_version = _prompt_version(config, prompt_name)
    prompt_path = Path("prompts") / f"{prompt_version}.md"
    prompt_text = (
        prompt_path.read_text(encoding="utf-8") if prompt_path.exists() else prompt_version
    )
    model_id = _model_id(config)
    text = _node_text(node)
    input_payload = {
        "doc_id": node.doc_id,
        "node_id": node.node_id,
        "node_kind": node.node_kind.value,
        "heading": node.heading,
        "text": text,
        "source_hash": node.hash,
    }
    payload, cache_key, was_cache_hit = client.complete_json(
        prompt_name=prompt_name,
        prompt_text=prompt_text,
        input_payload=input_payload,
        model_id=model_id,
        compute=_heuristic_enrichment,
    )
    enriched = EnrichedNode(
        doc_id=node.doc_id,
        scope=node.scope,
        node_id=node.node_id,
        node_kind=node.node_kind,
        heading=node.heading,
        text_summary=str(payload["text_summary"]),
        keywords=[str(item) for item in payload.get("keywords", [])],
        obligations=[str(item) for item in payload.get("obligations", [])],
        definitions=[str(item) for item in payload.get("definitions", [])],
        source_hash=node.hash,
        prompt_version=prompt_version,
        model_id=model_id,
        cache_key=cache_key,
        hash=stable_content_hash(payload, node.hash, prompt_version, model_id),
    )
    return enriched, was_cache_hit


def _heuristic_enrichment(payload: dict[str, Any]) -> dict[str, Any]:
    text = str(payload.get("text", ""))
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


def _prompt_version(config: dict[str, Any], prompt_name: str) -> str:
    prompts = config.get("prompts", {})
    if not isinstance(prompts, dict):
        return f"{prompt_name}.v1"
    return str(prompts.get(prompt_name, f"{prompt_name}.v1"))


def _model_id(config: dict[str, Any]) -> str:
    model = config.get("model", {})
    if not isinstance(model, dict):
        return "heuristic-local"
    return str(model.get("id", "heuristic-local"))


if __name__ == "__main__":
    main()
