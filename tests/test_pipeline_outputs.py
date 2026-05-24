from __future__ import annotations

from pathlib import Path

from frtb_align.common.io import read_jsonl
from frtb_align.common.schema import AlignmentRecord, DictionaryTerm, EnrichedNode


def test_generated_enriched_outputs_validate() -> None:
    enriched_root = Path("data/enriched")
    if not enriched_root.exists():
        return

    for jsonl_path in sorted(enriched_root.glob("*/*.jsonl")):
        # Skip agent-written side-car files; they follow a different schema
        # (semantic enrichment records, not deterministic EnrichedNode).
        if jsonl_path.name == "semantic_enrichment.jsonl":
            continue
        rows = 0
        for row in read_jsonl(jsonl_path):
            EnrichedNode.model_validate(row)
            rows += 1
        assert rows > 0


def test_generated_alignment_outputs_validate() -> None:
    alignments_root = Path("data/alignments")
    if not alignments_root.exists():
        return

    for jsonl_path in sorted(alignments_root.glob("*.jsonl")):
        rows = 0
        anchors: set[str] = set()
        for row in read_jsonl(jsonl_path):
            record = AlignmentRecord.model_validate(row)
            anchors.add(record.anchor_node_id)
            rows += 1
        assert rows > 0
        assert anchors


def test_generated_dictionary_outputs_validate() -> None:
    dictionary_path = Path("data/dictionary/terms.jsonl")
    if not dictionary_path.exists():
        return

    rows = 0
    for row in read_jsonl(dictionary_path):
        DictionaryTerm.model_validate(row)
        rows += 1
    assert rows > 0
