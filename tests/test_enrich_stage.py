from __future__ import annotations

from pathlib import Path

from frtb_align.common.io import read_yaml_config
from frtb_align.common.llm import CachedJsonClient
from frtb_align.common.schema import Node
from frtb_align.enrich.run import enrich_node


def test_enrich_node_uses_cache_for_repeated_input(tmp_path: Path) -> None:
    config = read_yaml_config(Path("config/pipeline.yaml"))
    node = Node.model_validate(next(iter_sample_node()))
    client = CachedJsonClient(tmp_path)

    first, first_hit = enrich_node(node, config, client)
    second, second_hit = enrich_node(node, config, client)

    assert not first_hit
    assert second_hit
    assert first.hash == second.hash
    assert first.keywords


def iter_sample_node() -> object:
    yield from read_yaml_safe_jsonl(Path("data/parsed/BCBS/market-risk.jsonl"))


def read_yaml_safe_jsonl(path: Path) -> list[dict[str, object]]:
    import json

    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
