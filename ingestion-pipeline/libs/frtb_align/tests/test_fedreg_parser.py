from __future__ import annotations

from pathlib import Path

from frtb_align.common.schema import Scope
from frtb_align.parse.adapters._fedreg_url import FederalRegisterUrlConfig
from frtb_align.parse.adapters.fedreg import FedregConfig, parse_file

FIXTURE_DIR = Path("ingestion-pipeline/libs/frtb_align/tests/fixtures/fedreg")


def test_fedreg_fixture_splits_scopes_and_formulas() -> None:
    result = parse_file(_fixture_config())

    commentary = result.nodes_by_scope[Scope.COMMENTARY.value]
    market = result.nodes_by_scope[Scope.MARKET_RISK.value]
    cva = result.nodes_by_scope[Scope.CVA.value]
    other = result.nodes_by_scope[Scope.OTHER.value]

    assert commentary[0].node_kind == "section"
    assert commentary[1].cross_refs == ["§__.211"]
    assert market[0].node_id == "US_NPR_2023:§__.211"
    assert any(node.text.startswith("(b) The residual risk add-on") for node in market)
    assert any(node.formulas and node.formulas[0].gid == "EP18SE23.142" for node in market)
    assert cva[0].node_id == "US_NPR_2023:§__.222"
    assert other[0].node_id == "US_NPR_2023:§3.1"
    assert all(
        node.source.url.startswith("https://www.federalregister.gov/documents/")
        for node in market
    )


def test_real_fedreg_output_has_expected_core_sections() -> None:
    result = parse_file(
        FedregConfig(
            doc_id="US_NPR_2023",
            source_file=Path("ingestion-pipeline/libs/frtb_align/reference/US-NPR-2023-19200.xml"),
            url=_url_config(),
        )
    )
    market_ids = {node.node_id for node in result.nodes_by_scope[Scope.MARKET_RISK.value]}
    cva_ids = {node.node_id for node in result.nodes_by_scope[Scope.CVA.value]}

    assert "US_NPR_2023:§__.201" in market_ids
    assert "US_NPR_2023:§__.217" in market_ids
    assert "US_NPR_2023:§__.220" in cva_ids
    assert result.index.scope_counts[Scope.COMMENTARY.value] > 0
    assert result.index.scope_counts[Scope.OTHER.value] > 0


def test_real_fedreg_2026_handles_flat_common_rule_and_formula_assets() -> None:
    result = parse_file(
        FedregConfig(
            doc_id="US_NPR_2026",
            source_file=Path("ingestion-pipeline/libs/frtb_align/reference/US-NPR-2026/US-NPR-2026-05959.xml"),
            url=FederalRegisterUrlConfig(
                year="2026",
                month="03",
                day="27",
                fr_doc_no="2026-05959",
                slug=(
                    "regulatory-capital-rule-category-i-and-ii-banking-organizations-"
                    "banking-organizations-with"
                ),
            ),
            html_file=Path("ingestion-pipeline/libs/frtb_align/reference/US-NPR-2026/US-NPR-2026.html"),
            html_assets_dir=Path("ingestion-pipeline/libs/frtb_align/reference/US-NPR-2026/US-NPR-2026_files"),
        )
    )
    market = result.nodes_by_scope[Scope.MARKET_RISK.value]
    cva = result.nodes_by_scope[Scope.CVA.value]
    market_ids = {node.node_id for node in market}
    formulas = [formula for node in [*market, *cva] for formula in node.formulas]
    resolved = [formula for formula in formulas if formula.image_path]

    assert "US_NPR_2026:§__.201" in market_ids
    assert "US_NPR_2026:§__.217" in market_ids
    assert formulas
    assert len(resolved) / len(formulas) >= 0.95


def _fixture_config() -> FedregConfig:
    return FedregConfig(
        doc_id="US_NPR_2023",
        source_file=FIXTURE_DIR / "us_npr_2023_sample.xml",
        url=_url_config(),
    )


def _url_config() -> FederalRegisterUrlConfig:
    return FederalRegisterUrlConfig(
        year="2023",
        month="09",
        day="18",
        fr_doc_no="2023-19200",
        slug=(
            "regulatory-capital-rule-large-banking-organizations-and-banking-organizations-"
            "with-significant-trading-activity"
        ),
    )
