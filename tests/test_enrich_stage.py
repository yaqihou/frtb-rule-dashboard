from __future__ import annotations

import json
from pathlib import Path

from frtb_align.common.schema import Node
from frtb_align.enrich.run import enrich_node


def test_enrich_node_is_deterministic_and_lexical() -> None:
    """Lexical enrichment must produce identical records for identical inputs."""
    sample = next(iter(_iter_sample_nodes()))
    node = Node.model_validate(sample)

    first = enrich_node(node)
    second = enrich_node(node)

    assert first.hash == second.hash
    assert first.model_dump() == second.model_dump()
    # Sanity: the lexical helpers actually produce content for a real BCBS node.
    assert first.keywords
    assert first.source_hash == node.hash


def _iter_sample_nodes() -> list[dict[str, object]]:
    path = Path("data/parsed/BCBS/market-risk.jsonl")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
