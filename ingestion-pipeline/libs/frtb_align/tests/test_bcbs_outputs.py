from __future__ import annotations

from pathlib import Path

from frtb_align.common.io import read_jsonl
from frtb_align.common.schema import Node, ParseIndex


def test_generated_parse_outputs_validate() -> None:
    parsed_root = Path("data/parsed")
    if not parsed_root.exists():
        return

    for parsed_dir in sorted(path for path in parsed_root.iterdir() if path.is_dir()):
        _validate_parsed_dir(parsed_dir)


def _validate_parsed_dir(parsed_dir: Path) -> None:
    if not parsed_dir.exists():
        return

    total = 0
    for jsonl_path in sorted(parsed_dir.glob("*.jsonl")):
        for row in read_jsonl(jsonl_path):
            Node.model_validate(row)
            total += 1

    index = ParseIndex.model_validate_json((parsed_dir / "index.json").read_text(encoding="utf-8"))
    assert total == sum(index.scope_counts.values())
