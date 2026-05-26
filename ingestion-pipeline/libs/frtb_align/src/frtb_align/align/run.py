from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import click
from rank_bm25 import BM25Okapi

from frtb_align.common.hashing import stable_content_hash
from frtb_align.common.io import read_jsonl, read_yaml_config, write_jsonl_atomic
from frtb_align.common.logging import configure_logging, stage_timer
from frtb_align.common.schema import AlignmentRecord, AlignmentRelation, EnrichedNode, Scope
from frtb_align.common.text import chapter_key, tokenize

STAGE_VERSION = "align.lexical.v1"
TARGET_DOCS = ["US_NPR_2023", "EU", "US_NPR_2026"]


@dataclass(frozen=True)
class SearchDoc:
    node: EnrichedNode
    text: str
    tokens: list[str]


@click.command()
@click.option("--anchor-doc", default="BCBS", show_default=True)
@click.option("--target-doc", multiple=True)
@click.option("--top-k", default=5, show_default=True)
def main(anchor_doc: str, target_doc: tuple[str, ...], top_k: int) -> None:
    run_id = configure_logging()
    config = read_yaml_config(Path("ingestion-pipeline/libs/frtb_align/config/pipeline.yaml"))
    paths = config["paths"]
    if not isinstance(paths, dict):
        raise TypeError("paths config must be a mapping")
    enriched_root = Path(str(paths["enriched_dir"]))
    output_root = Path(str(paths["alignments_dir"]))
    targets = list(target_doc) if target_doc else TARGET_DOCS
    with stage_timer("align", run_id=run_id, anchor_doc=anchor_doc):
        counts = run_alignment(anchor_doc, targets, top_k, enriched_root, output_root)
    click.echo(f"aligned {anchor_doc}: {counts}")


def run_alignment(
    anchor_doc: str, targets: list[str], top_k: int, enriched_root: Path, output_root: Path
) -> dict[str, int]:
    anchors = _load_search_docs(enriched_root / anchor_doc, Scope.MARKET_RISK.value)
    if not anchors:
        raise click.ClickException(f"no enriched market-risk anchors found for {anchor_doc}")
    counts: Counter[str] = Counter()
    manifest: dict[str, Any] = {
        "anchor_doc_id": anchor_doc,
        "stage_version": STAGE_VERSION,
        "targets": {},
        "generated_at": datetime.now(UTC).isoformat(),
    }
    for target in targets:
        candidates = _load_search_docs(enriched_root / target, Scope.MARKET_RISK.value)
        if not candidates:
            continue
        records = align_pair(anchor_doc, target, anchors, candidates, top_k)
        write_jsonl_atomic(output_root / f"{anchor_doc}_vs_{target}.jsonl", records)
        counts[target] = len(records)
        unmatched = sum(
            1 for record in records if record.relation == AlignmentRelation.UNMATCHED_CANDIDATE
        )
        anchored = [
            record for record in records if record.relation != AlignmentRelation.UNMATCHED_CANDIDATE
        ]
        manifest["targets"][target] = {
            "records": len(records),
            "anchors_with_matches": len(
                {record.anchor_node_id for record in anchored if record.anchor_node_id is not None}
            ),
            "candidates_total": len(candidates),
            "candidates_matched": len(candidates) - unmatched,
            "candidates_unmatched": unmatched,
        }
    output_root.mkdir(parents=True, exist_ok=True)
    (output_root / f"{anchor_doc}_index.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return dict(sorted(counts.items()))


def align_pair(
    anchor_doc: str,
    target_doc: str,
    anchors: list[SearchDoc],
    candidates: list[SearchDoc],
    top_k: int,
) -> list[AlignmentRecord]:
    bm25 = BM25Okapi([candidate.tokens for candidate in candidates])
    records: list[AlignmentRecord] = []
    covered_candidate_ids: set[str] = set()
    for anchor in anchors:
        scores = bm25.get_scores(anchor.tokens)
        ranked = sorted(enumerate(scores), key=lambda item: float(item[1]), reverse=True)[:top_k]
        max_score = float(ranked[0][1]) if ranked else 0.0
        for rank, (candidate_index, score_value) in enumerate(ranked, start=1):
            candidate = candidates[candidate_index]
            score = round(float(score_value), 6)
            relation = _relation(anchor, candidate, score, max_score)
            if relation != AlignmentRelation.NO_MATCH:
                covered_candidate_ids.add(candidate.node.node_id)
            records.append(
                AlignmentRecord(
                    anchor_doc_id=anchor_doc,
                    anchor_node_id=anchor.node.node_id,
                    candidate_doc_id=target_doc,
                    candidate_node_id=candidate.node.node_id,
                    rank=rank,
                    score=score,
                    relation=relation,
                    method=STAGE_VERSION,
                    explanation=_explanation(anchor, candidate, relation, score),
                    source_hashes={
                        "anchor": anchor.node.source_hash,
                        "candidate": candidate.node.source_hash,
                    },
                    hash=stable_content_hash(
                        anchor.node.node_id, candidate.node.node_id, rank, score, relation.value
                    ),
                )
            )
    for candidate in candidates:
        if candidate.node.node_id in covered_candidate_ids:
            continue
        records.append(
            AlignmentRecord(
                anchor_doc_id=anchor_doc,
                anchor_node_id=None,
                candidate_doc_id=target_doc,
                candidate_node_id=candidate.node.node_id,
                rank=0,
                score=0.0,
                relation=AlignmentRelation.UNMATCHED_CANDIDATE,
                method=STAGE_VERSION,
                explanation=(
                    f"no {anchor_doc} anchor produced a positive lexical match for "
                    f"{candidate.node.node_id}; candidate appears unique to {target_doc}."
                ),
                source_hashes={"candidate": candidate.node.source_hash},
                hash=stable_content_hash(
                    "", candidate.node.node_id, 0, 0.0, AlignmentRelation.UNMATCHED_CANDIDATE.value
                ),
            )
        )
    return records


def _load_search_docs(doc_dir: Path, scope: str) -> list[SearchDoc]:
    path = doc_dir / f"{scope}.jsonl"
    if not path.exists():
        return []
    docs: list[SearchDoc] = []
    for row in read_jsonl(path):
        node = EnrichedNode.model_validate(row)
        if not node.text_summary.strip():
            continue
        text = " ".join([node.heading or "", node.text_summary, " ".join(node.keywords)])
        tokens = tokenize(text)
        if tokens:
            docs.append(SearchDoc(node=node, text=text, tokens=tokens))
    return docs


def _relation(
    anchor: SearchDoc, candidate: SearchDoc, score: float, max_score: float
) -> AlignmentRelation:
    if score <= 0:
        return AlignmentRelation.NO_MATCH
    anchor_keywords = set(anchor.node.keywords)
    candidate_keywords = set(candidate.node.keywords)
    overlap = len(anchor_keywords & candidate_keywords)
    if score >= max_score * 0.9 and overlap >= 4:
        return AlignmentRelation.EQUIVALENT
    if overlap >= 2:
        return AlignmentRelation.PARTIAL
    return AlignmentRelation.RELATED


def _explanation(
    anchor: SearchDoc, candidate: SearchDoc, relation: AlignmentRelation, score: float
) -> str:
    overlap = sorted(set(anchor.node.keywords) & set(candidate.node.keywords))[:8]
    chapter = chapter_key(anchor.node.node_id)
    overlap_text = ", ".join(overlap) if overlap else "no high-frequency keyword overlap"
    return f"{relation.value} lexical match for {chapter}; score={score}; overlap={overlap_text}."


if __name__ == "__main__":
    main()
