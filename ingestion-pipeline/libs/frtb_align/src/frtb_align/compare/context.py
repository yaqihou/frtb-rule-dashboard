"""Deterministic per-cluster context bundler for the comparison writer agent.

Given a ``cluster_id``, produces a JSON bundle containing:

- The cluster definition.
- Selected EU and US 2026 parsed nodes (full text + anchor metadata) chosen by
  (1) seed-section match, (2) keyword match against enriched ``keywords`` /
  ``heading``, and (3) one-hop expansion via the Layer A alignment graph.
- The Layer A alignment rows linking the selected EU and US 2026 nodes.

Outputs are stable for a given input snapshot: row ordering is sorted, node
selection is set-based, and node caps are applied after sorting. The bundle is
content-hashed so the writer's ``provenance.context_bundle_hash`` can be
audited.

This module is pure-Python and does not call any LLM. See ``frtb-comparison-writer``
skill for the writer side.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from frtb_align.common.hashing import canonical_json, sha256_text
from frtb_align.common.io import read_jsonl
from frtb_align.compare.taxonomy import Cluster, get_cluster

PARSED_ROOT = Path("data/parsed")
ENRICHED_ROOT = Path("data/enriched")
ALIGN_ROOT = Path("data/alignments")

MAX_NODES_PER_SIDE = 30
MAX_ALIGNMENT_ROWS = 60
EXPANSION_RANK_LIMIT = 3  # only top-3 BM25 hits considered for graph expansion


@dataclass(frozen=True)
class _IndexedDoc:
    nodes_by_id: dict[str, dict[str, Any]]
    enriched_by_id: dict[str, dict[str, Any]]


def _load_doc(doc_id: str) -> _IndexedDoc:
    parsed_path = PARSED_ROOT / doc_id / "market-risk.jsonl"
    enriched_path = ENRICHED_ROOT / doc_id / "market-risk.jsonl"
    parsed = {row["node_id"]: row for row in read_jsonl(parsed_path)}
    enriched = (
        {row["node_id"]: row for row in read_jsonl(enriched_path)}
        if enriched_path.exists()
        else {}
    )
    return _IndexedDoc(nodes_by_id=parsed, enriched_by_id=enriched)


def _load_alignments(anchor_doc: str, target_doc: str) -> list[dict[str, Any]]:
    path = ALIGN_ROOT / f"{anchor_doc}_vs_{target_doc}.jsonl"
    if not path.exists():
        return []
    return list(read_jsonl(path))


def _keyword_hit(
    node: dict[str, Any],
    enriched: dict[str, Any] | None,
    keywords: Iterable[str],
) -> bool:
    haystack_parts = [
        (node.get("heading") or "").lower(),
        (node.get("heading_label") or "").lower(),
        (node.get("text") or "").lower(),
    ]
    if enriched is not None:
        haystack_parts.append(" ".join(enriched.get("keywords") or []).lower())
    haystack = " ".join(haystack_parts)
    return any(kw.lower() in haystack for kw in keywords)


def _seed_node_ids(doc: _IndexedDoc, seed_headings: Iterable[str]) -> set[str]:
    """Select all nodes (section + descendant paragraphs) for each seed heading_label."""
    seed_set = set(seed_headings)
    if not seed_set:
        return set()
    # First find section node_ids whose heading_label is a seed.
    section_ids: set[str] = set()
    for node_id, node in doc.nodes_by_id.items():
        if node.get("node_kind") == "section" and (node.get("heading_label") or "") in seed_set:
            section_ids.add(node_id)
    # Then include children whose parent (transitively) is one of those sections.
    selected: set[str] = set(section_ids)
    # BFS over parent_node_id links.
    changed = True
    while changed:
        changed = False
        for node_id, node in doc.nodes_by_id.items():
            if node_id in selected:
                continue
            parent = node.get("parent_node_id")
            if parent and parent in selected:
                selected.add(node_id)
                changed = True
    return selected


def _keyword_node_ids(doc: _IndexedDoc, keywords: Iterable[str]) -> set[str]:
    if not keywords:
        return set()
    keywords = list(keywords)
    matches: set[str] = set()
    for node_id, node in doc.nodes_by_id.items():
        enriched = doc.enriched_by_id.get(node_id)
        if _keyword_hit(node, enriched, keywords):
            matches.add(node_id)
    return matches


def _expand_via_alignments(
    seed_ids_eu: set[str],
    seed_ids_us: set[str],
    eu_to_us: list[dict[str, Any]],
    us_to_eu: list[dict[str, Any]],
) -> tuple[set[str], set[str]]:
    """One-hop graph expansion using top-N alignment edges."""
    expanded_eu = set(seed_ids_eu)
    expanded_us = set(seed_ids_us)
    for row in eu_to_us:
        if row.get("rank", 0) > EXPANSION_RANK_LIMIT:
            continue
        if row.get("relation") in ("no_match", "unmatched_candidate"):
            continue
        anchor = row.get("anchor_node_id")
        candidate = row.get("candidate_node_id")
        if anchor in seed_ids_eu and candidate:
            expanded_us.add(candidate)
    for row in us_to_eu:
        if row.get("rank", 0) > EXPANSION_RANK_LIMIT:
            continue
        if row.get("relation") in ("no_match", "unmatched_candidate"):
            continue
        anchor = row.get("anchor_node_id")
        candidate = row.get("candidate_node_id")
        if anchor in seed_ids_us and candidate:
            expanded_eu.add(candidate)
    return expanded_eu, expanded_us


def _node_summary(node: dict[str, Any]) -> dict[str, Any]:
    """Minimal node view written into the bundle."""
    src = node.get("source") or {}
    return {
        "node_id": node["node_id"],
        "node_kind": node.get("node_kind"),
        "heading": node.get("heading"),
        "heading_label": node.get("heading_label"),
        "text": node.get("text", ""),
        "url": src.get("url"),
        "anchor": src.get("anchor"),
        "source_hash": node.get("hash"),
        "parent_node_id": node.get("parent_node_id"),
    }


def _relevant_alignments(
    rows: list[dict[str, Any]],
    anchor_ids: set[str],
    candidate_ids: set[str],
) -> list[dict[str, Any]]:
    matched = [
        r for r in rows
        if r.get("anchor_node_id") in anchor_ids
        and r.get("candidate_node_id") in candidate_ids
        and r.get("relation") not in ("no_match", "unmatched_candidate")
    ]
    matched.sort(
        key=lambda r: (
            -float(r.get("score") or 0.0),
            r.get("anchor_node_id") or "",
            r.get("candidate_node_id") or "",
        )
    )
    return matched[:MAX_ALIGNMENT_ROWS]


def build_bundle(cluster_id: str) -> dict[str, Any]:
    cluster: Cluster = get_cluster(cluster_id)
    eu = _load_doc("EU")
    us = _load_doc("US_NPR_2026")
    eu_to_us = _load_alignments("EU", "US_NPR_2026")
    us_to_eu = _load_alignments("US_NPR_2026", "EU")

    eu_seeds = _seed_node_ids(eu, cluster.eu_seed_articles)
    us_seeds = _seed_node_ids(us, cluster.us2026_seed_sections)

    eu_kw = _keyword_node_ids(eu, cluster.keywords)
    us_kw = _keyword_node_ids(us, cluster.keywords)

    eu_selected = eu_seeds | eu_kw
    us_selected = us_seeds | us_kw

    eu_selected, us_selected = _expand_via_alignments(eu_selected, us_selected, eu_to_us, us_to_eu)

    # Sort and cap per side; prefer sections + seed-matched nodes first.
    def _sort_key(doc: _IndexedDoc, seeds: set[str]) -> Any:
        def key(node_id: str) -> tuple[int, int, str]:
            n = doc.nodes_by_id[node_id]
            in_seed = 0 if node_id in seeds else 1
            kind_priority = 0 if n.get("node_kind") == "section" else 1
            return (in_seed, kind_priority, node_id)
        return key

    eu_ids = sorted(
        eu_selected & eu.nodes_by_id.keys(),
        key=_sort_key(eu, eu_seeds),
    )[:MAX_NODES_PER_SIDE]
    us_ids = sorted(
        us_selected & us.nodes_by_id.keys(),
        key=_sort_key(us, us_seeds),
    )[:MAX_NODES_PER_SIDE]

    eu_id_set = set(eu_ids)
    us_id_set = set(us_ids)

    bundle: dict[str, Any] = {
        "cluster": cluster.model_dump(),
        "eu_nodes": [_node_summary(eu.nodes_by_id[nid]) for nid in eu_ids],
        "us2026_nodes": [_node_summary(us.nodes_by_id[nid]) for nid in us_ids],
        "alignments_eu_to_us": _relevant_alignments(eu_to_us, eu_id_set, us_id_set),
        "alignments_us_to_eu": _relevant_alignments(us_to_eu, us_id_set, eu_id_set),
        "limits": {
            "max_nodes_per_side": MAX_NODES_PER_SIDE,
            "max_alignment_rows": MAX_ALIGNMENT_ROWS,
            "expansion_rank_limit": EXPANSION_RANK_LIMIT,
        },
    }
    bundle["bundle_hash"] = sha256_text(canonical_json(bundle))
    return bundle


def write_bundle(cluster_id: str, output_path: Path) -> Path:
    bundle = build_bundle(cluster_id)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(bundle, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return output_path
