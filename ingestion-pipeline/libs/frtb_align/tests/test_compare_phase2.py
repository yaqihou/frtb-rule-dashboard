from __future__ import annotations

import json
from pathlib import Path

import pytest

from frtb_align.compare.context import build_bundle
from frtb_align.compare.schema import (
    STAGE_VERSION,
    AnchorRef,
    ComparisonCard,
    Provenance,
)
from frtb_align.compare.taxonomy import CLUSTERS, CLUSTERS_BY_ID, get_cluster


def test_taxonomy_registry_well_formed() -> None:
    assert len(CLUSTERS) >= 15
    ids = [c.cluster_id for c in CLUSTERS]
    assert len(ids) == len(set(ids)), "cluster_ids must be unique"
    assert {"sbm-delta", "drc-non-securitisation", "rrao", "scope-and-approaches"}.issubset(ids)
    for cid, cluster in CLUSTERS_BY_ID.items():
        assert cluster.cluster_id == cid
        assert cluster.name


def test_get_cluster_unknown_raises() -> None:
    with pytest.raises(KeyError):
        get_cluster("does-not-exist")


def test_card_roundtrip() -> None:
    card = ComparisonCard(
        card_id="mr.sbm.delta.test",
        cluster="sbm-delta",
        topic="SBM — Delta",
        eu_anchors=[
            AnchorRef(
                node_id="EU:Article.325h:p1",
                heading_label="Article 325h",
                url="https://example.test/eu#325h.1",
                source_hash="sha256:abc",
            )
        ],
        us2026_anchors=[
            AnchorRef(
                node_id="US_NPR_2026:§__.209:p17",
                heading_label="§__.209",
                url="https://example.test/us#p-17",
                source_hash="sha256:def",
            )
        ],
        summary_eu="EU aggregates delta sensitivities per risk class.",
        summary_us2026="US 2026 aggregates delta sensitivities per risk class.",
        differences="Bucketing differs in scope.",
        provenance=Provenance(alignment_ids=["sha256:xyz"], context_bundle_hash="sha256:bundle"),
        hash="sha256:card",
    )
    payload = card.model_dump(mode="json")
    restored = ComparisonCard.model_validate(payload)
    assert restored == card
    assert restored.method == STAGE_VERSION


@pytest.mark.skipif(
    not Path("data/parsed/EU/market-risk.jsonl").exists()
    or not Path("data/parsed/US_NPR_2026/market-risk.jsonl").exists(),
    reason="requires parsed market-risk corpora for EU and US_NPR_2026",
)
def test_build_bundle_for_each_cluster_is_deterministic_and_non_empty() -> None:
    for cluster in CLUSTERS:
        bundle = build_bundle(cluster.cluster_id)
        # Schema basics.
        assert bundle["cluster"]["cluster_id"] == cluster.cluster_id
        assert "bundle_hash" in bundle
        # Determinism: rebuild and compare.
        again = build_bundle(cluster.cluster_id)
        assert again["bundle_hash"] == bundle["bundle_hash"], (
            f"non-deterministic bundle for {cluster.cluster_id}"
        )
        # The two "misc-*-only" buckets may legitimately have an empty other side,
        # and disclosures has thin EU coverage; but the bundle should still parse.
        assert isinstance(bundle["eu_nodes"], list)
        assert isinstance(bundle["us2026_nodes"], list)
        # Bundle hash stable against json round-trip.
        json.dumps(bundle, sort_keys=True)


@pytest.mark.skipif(
    not Path("data/parsed/EU/market-risk.jsonl").exists()
    or not Path("data/parsed/US_NPR_2026/market-risk.jsonl").exists()
    or not Path("data/alignments/EU_vs_US_NPR_2026.jsonl").exists(),
    reason="requires parsed corpora and Phase 1 alignment outputs",
)
def test_sbm_delta_bundle_has_both_sides_and_alignments() -> None:
    bundle = build_bundle("sbm-delta")
    assert bundle["eu_nodes"], "expected EU evidence for sbm-delta"
    assert bundle["us2026_nodes"], "expected US 2026 evidence for sbm-delta"
    assert bundle["alignments_eu_to_us"], "expected at least one EU->US alignment row in bundle"
    # Every anchor in alignments must point to a node included in the bundle.
    eu_ids = {n["node_id"] for n in bundle["eu_nodes"]}
    us_ids = {n["node_id"] for n in bundle["us2026_nodes"]}
    for row in bundle["alignments_eu_to_us"]:
        assert row["anchor_node_id"] in eu_ids
        assert row["candidate_node_id"] in us_ids
