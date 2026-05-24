from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import click

from frtb_align.common.hashing import stable_content_hash
from frtb_align.common.io import read_jsonl, read_yaml_config, write_jsonl_atomic
from frtb_align.common.logging import configure_logging, stage_timer
from frtb_align.common.schema import DictionaryTerm, EnrichedNode

STAGE_VERSION = "dictionary.heuristic.v1"
TERM_RE = re.compile(r"\b[A-Z][A-Za-z]+(?:\s+[A-Z]?[A-Za-z]+){0,4}\b")
TERM_STOPWORDS = {
    "Article",
    "For",
    "If",
    "In",
    "Market Risk",
    "The",
    "This",
    "Where",
}


@click.command()
def main() -> None:
    run_id = configure_logging()
    config = read_yaml_config(Path("config/pipeline.yaml"))
    paths = config["paths"]
    if not isinstance(paths, dict):
        raise TypeError("paths config must be a mapping")
    with stage_timer("dictionary", run_id=run_id):
        count = build_dictionary(
            Path(str(paths["enriched_dir"])), Path(str(paths["dictionary_dir"]))
        )
    click.echo(f"dictionary terms: {count}")


def build_dictionary(enriched_root: Path, output_root: Path) -> int:
    by_term: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "docs": set(),
            "node_ids": set(),
            "definitions": set(),
            "keywords": Counter(),
            "occurrence_count": 0,
        }
    )
    for doc_dir in sorted(path for path in enriched_root.iterdir() if path.is_dir()):
        for jsonl_path in sorted(doc_dir.glob("*.jsonl")):
            # Skip agent-written side-cars; they have a different schema.
            if jsonl_path.name == "semantic_enrichment.jsonl":
                continue
            for row in read_jsonl(jsonl_path):
                node = EnrichedNode.model_validate(row)
                terms = set(node.definitions) | set(_candidate_terms(node))
                for term in terms:
                    normalized = _normalize_term(term)
                    if not _keep_term(normalized):
                        continue
                    item = by_term[normalized]
                    item["docs"].add(node.doc_id)
                    item["node_ids"].add(node.node_id)
                    item["definitions"].update(node.definitions)
                    item["keywords"].update(node.keywords)
                    item["occurrence_count"] += 1

    records = [_term_record(term, payload) for term, payload in sorted(by_term.items())]
    output_root.mkdir(parents=True, exist_ok=True)
    write_jsonl_atomic(output_root / "terms.jsonl", records)
    index = {
        "stage_version": STAGE_VERSION,
        "term_count": len(records),
        "generated_at": datetime.now(UTC).isoformat(),
    }
    (output_root / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return len(records)


def _candidate_terms(node: EnrichedNode) -> list[str]:
    text = " ".join([node.heading or "", node.text_summary])
    return [" ".join(match.group(0).split()) for match in TERM_RE.finditer(text)]


def _normalize_term(term: str) -> str:
    return " ".join(term.strip(" .;:()[]{}\"'\u201c\u201d").split()).lower()


def _keep_term(term: str) -> bool:
    if not term or len(term) < 4 or len(term) > 80:
        return False
    return term.title() not in TERM_STOPWORDS


def _term_record(term: str, payload: dict[str, Any]) -> DictionaryTerm:
    keywords = [item for item, _count in payload["keywords"].most_common(12)]
    node_ids = sorted(payload["node_ids"])
    docs = sorted(payload["docs"])
    definitions = sorted(payload["definitions"], key=str.lower)[:8]
    return DictionaryTerm(
        term_id=stable_content_hash(term).removeprefix("sha256:")[:16],
        term=term.title(),
        normalized_term=term,
        docs=docs,
        node_ids=node_ids,
        definitions=definitions,
        keywords=keywords,
        occurrence_count=int(payload["occurrence_count"]),
        hash=stable_content_hash(term, docs, node_ids, definitions, keywords),
    )


if __name__ == "__main__":
    main()
