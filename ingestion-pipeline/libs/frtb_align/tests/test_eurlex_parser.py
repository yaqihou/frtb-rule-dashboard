from __future__ import annotations

from pathlib import Path

from frtb_align.common.schema import Scope
from frtb_align.parse.adapters.eurlex import EurlexConfig, is_in_scope_article, parse_file


def test_eurlex_article_scope_filter_handles_frtb_range() -> None:
    assert is_in_scope_article("art_325")
    assert is_in_scope_article("art_325bp")
    assert is_in_scope_article("art_361")
    assert is_in_scope_article("art_377")
    assert not is_in_scope_article("art_324")
    assert not is_in_scope_article("art_325bq")
    assert not is_in_scope_article("art_378")


def test_real_eurlex_output_has_present_frtb_articles() -> None:
    result = parse_file(
        EurlexConfig(
            doc_id="EU",
            source_file=Path("ingestion-pipeline/libs/frtb_align/reference/EU-Rule-575-2013.html"),
            celex_id="02013R0575-20260101",
        )
    )

    market = result.nodes_by_scope[Scope.MARKET_RISK.value]
    node_ids = {node.node_id for node in market}

    assert "EU:Article.325" in node_ids
    assert "EU:Article.325bp" in node_ids
    assert "EU:Article.361" in node_ids
    assert "EU:Article.378" not in node_ids
    assert len(market) == 648
