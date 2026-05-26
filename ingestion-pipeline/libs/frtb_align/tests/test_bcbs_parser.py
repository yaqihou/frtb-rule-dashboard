from __future__ import annotations

import json
from pathlib import Path

import pytest

from frtb_align.parse.adapters.bcbs import BcbsConfig, parse_file

FIXTURE_DIR = Path("ingestion-pipeline/libs/frtb_align/tests/fixtures/bcbs")


@pytest.mark.parametrize(
    "fixture_name",
    [
        "mar10_general_terminology.html",
        "mar21_with_table.html",
        "mar22_with_formula.html",
        "mar23_with_footnote.html",
    ],
)
def test_bcbs_fixture_snapshots(snapshot: object, fixture_name: str) -> None:
    result = parse_file(
        BcbsConfig(
            doc_id="BCBS",
            source_file=FIXTURE_DIR / fixture_name,
            inforce="20230101",
            published="20200327",
        )
    )
    rows = result.nodes_by_scope.get("market-risk", [])
    payload = "".join(
        json.dumps(row.model_dump(mode="json"), ensure_ascii=False, sort_keys=True) + "\n"
        for row in rows
    )
    snapshot.assert_match(payload, fixture_name.replace(".html", ".jsonl"))


def test_bcbs_fixture_table_formula_footnote() -> None:
    table_result = parse_file(
        BcbsConfig("BCBS", FIXTURE_DIR / "mar21_with_table.html", "20230101", "20200327")
    )
    table_node = table_result.nodes_by_scope["market-risk"][1]
    assert table_node.node_id == "MAR21.42"
    assert table_node.tables[0].rows == [["Tenor", "Risk weight"], ["1 year", "1.6%"]]

    formula_result = parse_file(
        BcbsConfig("BCBS", FIXTURE_DIR / "mar22_with_formula.html", "20230101", "20200327")
    )
    formula_node = formula_result.nodes_by_scope["market-risk"][0]
    assert formula_node.formulas[0].format == "mathml"
    assert "<math>" in (formula_node.formulas[0].content or "")

    footnote_result = parse_file(
        BcbsConfig("BCBS", FIXTURE_DIR / "mar23_with_footnote.html", "20230101", "20200327")
    )
    footnote_node = footnote_result.nodes_by_scope["market-risk"][0]
    assert footnote_node.footnotes[0].footnote_id == "MAR_23_1_1"
    assert footnote_node.footnotes[0].text == "Footnote text for residual risk."
