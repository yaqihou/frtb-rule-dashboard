"""Phase 5 — renderer tests.

Covers ``frtb_align.compare.render``:

- ``group_by_cluster`` orders clusters by the registry and sorts by card_id.
- ``render_markdown`` emits headings, anchor links, summaries, differences,
  open questions, and absence evidence in deterministic order.
- ``render_html`` produces valid-ish HTML with anchor ``<a href>`` links and
  escapes the registered cluster name.
- ``build_section_pairs`` keeps only ``rank <= top_k`` and skips rows whose
  anchor or candidate is missing from the parsed indexes.
- ``render_appendix`` renders the table header and one row per pair.
- ``render_report`` end-to-end writes all three artifacts.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from frtb_align.compare.render import (
    _NodeMeta,
    build_section_pairs,
    group_by_cluster,
    load_cards,
    render_appendix,
    render_html,
    render_markdown,
    render_report,
)
from frtb_align.compare.schema import (
    AnchorRef,
    ComparisonCard,
    Provenance,
)


def _card(
    *,
    card_id: str,
    cluster: str,
    topic: str = "Topic",
    eu_anchors: list[AnchorRef] | None = None,
    us_anchors: list[AnchorRef] | None = None,
    summary_eu: str = "EU summary.",
    summary_us2026: str = "US summary.",
    differences: str = "Diff.",
    open_questions: list[str] | None = None,
) -> ComparisonCard:
    return ComparisonCard(
        card_id=card_id,
        cluster=cluster,
        topic=topic,
        eu_anchors=eu_anchors or [],
        us2026_anchors=us_anchors or [],
        summary_eu=summary_eu,
        summary_us2026=summary_us2026,
        differences=differences,
        open_questions=open_questions or [],
        provenance=Provenance(),
        hash="sha256:" + "0" * 64,
    )


def _ref(node_id: str, label: str, url: str) -> AnchorRef:
    return AnchorRef(
        node_id=node_id,
        heading_label=label,
        url=url,
        source_hash="sha256:" + "a" * 64,
    )


class TestGroupByCluster:
    def test_groups_respect_registry_order_and_sort_by_card_id(self) -> None:
        # scope-and-approaches comes before sbm-delta in CLUSTERS
        cards = [
            _card(card_id="card-z", cluster="sbm-delta"),
            _card(card_id="card-a", cluster="sbm-delta"),
            _card(card_id="card-x", cluster="scope-and-approaches"),
        ]
        buckets = group_by_cluster(cards)
        keys = [k for k, v in buckets.items() if v]
        assert keys.index("scope-and-approaches") < keys.index("sbm-delta")
        assert [c.card_id for c in buckets["sbm-delta"]] == ["card-a", "card-z"]


class TestRenderMarkdown:
    def test_emits_expected_sections(self) -> None:
        card = _card(
            card_id="c1",
            cluster="scope-and-approaches",
            topic="Scope and approaches",
            eu_anchors=[_ref("EU:Article.325", "Article 325", "https://eu.example/art325")],
            us_anchors=[_ref("US_NPR_2026:§__.201", "§__.201", "https://us.example/201")],
            summary_eu="Institutions shall calculate market risk requirements.",
            summary_us2026="A Board-regulated institution shall calculate the SA measure.",
            differences="Both regimes adopt a sensitivities-based standardised approach.",
            open_questions=["Reconcile DRC scope."],
        )
        md = render_markdown([card])
        assert "# EU vs US NPR 2026 — Market Risk Comparison" in md
        assert "## Scope and approaches" in md
        assert "### Scope and approaches — `c1`" in md
        assert "[EU:Article.325: Article 325](https://eu.example/art325)" in md
        assert "[US_NPR_2026:§__.201: §__.201](https://us.example/201)" in md
        assert "Institutions shall calculate" in md
        assert "Both regimes adopt" in md
        assert "- Reconcile DRC scope." in md

    def test_skips_empty_clusters(self) -> None:
        md = render_markdown([_card(card_id="c1", cluster="sbm-delta")])
        assert "## Scope and approaches" not in md
        assert "## SBM — Delta" in md


class TestRenderHtml:
    def test_html_contains_anchor_links_and_summaries(self) -> None:
        card = _card(
            card_id="c1",
            cluster="scope-and-approaches",
            topic="Scope",
            eu_anchors=[_ref("EU:Article.325", "Article 325", "https://eu.example/art325")],
        )
        html_out = render_html([card])
        assert "<!doctype html>" in html_out
        assert "<title>EU vs US NPR 2026" in html_out
        assert '<a href="https://eu.example/art325">' in html_out
        assert "EU:Article.325" in html_out
        # Topic is escaped, code-wrapped
        assert "<code>c1</code>" in html_out


class TestSectionPairs:
    def test_filters_by_topk_and_missing_indexes(self, tmp_path: Path) -> None:
        align = tmp_path / "EU_vs_US_NPR_2026.jsonl"
        rows = [
            {
                "anchor_doc_id": "EU",
                "anchor_node_id": "EU:A",
                "candidate_doc_id": "US_NPR_2026",
                "candidate_node_id": "US:1",
                "explanation": "",
                "hash": "sha256:" + "1" * 64,
                "method": "align.lexical.v1",
                "rank": 1,
                "relation": "partial",
                "score": 10.0,
                "source_hashes": {"anchor": "x", "candidate": "y"},
            },
            {  # rank 2 — dropped at top_k=1
                "anchor_doc_id": "EU",
                "anchor_node_id": "EU:A",
                "candidate_doc_id": "US_NPR_2026",
                "candidate_node_id": "US:2",
                "explanation": "",
                "hash": "sha256:" + "2" * 64,
                "method": "align.lexical.v1",
                "rank": 2,
                "relation": "partial",
                "score": 5.0,
                "source_hashes": {"anchor": "x", "candidate": "y"},
            },
            {  # missing candidate index — dropped
                "anchor_doc_id": "EU",
                "anchor_node_id": "EU:B",
                "candidate_doc_id": "US_NPR_2026",
                "candidate_node_id": "US:missing",
                "explanation": "",
                "hash": "sha256:" + "3" * 64,
                "method": "align.lexical.v1",
                "rank": 1,
                "relation": "partial",
                "score": 8.0,
                "source_hashes": {"anchor": "x", "candidate": "y"},
            },
        ]
        align.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
        eu = {"EU:A": _NodeMeta("Article A", "https://eu/a"), "EU:B": _NodeMeta("B", "https://eu/b")}
        us = {"US:1": _NodeMeta("§__.1", "https://us/1")}
        pairs = build_section_pairs(align, eu, us, top_k=1)
        assert len(pairs) == 1
        assert pairs[0].eu_node_id == "EU:A"
        assert pairs[0].us2026_node_id == "US:1"


class TestRenderAppendix:
    def test_table_shape(self, tmp_path: Path) -> None:
        align = tmp_path / "a.jsonl"
        align.write_text(
            json.dumps(
                {
                    "anchor_doc_id": "EU",
                    "anchor_node_id": "EU:A",
                    "candidate_doc_id": "US_NPR_2026",
                    "candidate_node_id": "US:1",
                    "explanation": "",
                    "hash": "sha256:" + "1" * 64,
                    "method": "align.lexical.v1",
                    "rank": 1,
                    "relation": "partial",
                    "score": 12.34,
                    "source_hashes": {"anchor": "x", "candidate": "y"},
                }
            )
            + "\n",
            encoding="utf-8",
        )
        eu = {"EU:A": _NodeMeta("Article A", "https://eu/a")}
        us = {"US:1": _NodeMeta("§__.1", "https://us/1")}
        md = render_appendix(build_section_pairs(align, eu, us))
        assert "| EU | US NPR 2026 | Relation | Score |" in md
        assert "[EU:A: Article A](https://eu/a)" in md
        assert "12.34" in md


class TestRenderReport:
    def test_writes_three_artifacts(self, tmp_path: Path) -> None:
        # Reports dir
        reports_dir = tmp_path / "reports"
        report_dir = reports_dir / "eu_vs_us2026"
        report_dir.mkdir(parents=True)
        card = _card(
            card_id="c1",
            cluster="scope-and-approaches",
            topic="Scope",
            eu_anchors=[_ref("EU:A", "Article A", "https://eu/a")],
            us_anchors=[_ref("US:1", "§__.1", "https://us/1")],
        )
        (report_dir / "cards.jsonl").write_text(
            card.model_dump_json() + "\n", encoding="utf-8"
        )

        # Parsed dir (minimal)
        parsed_dir = tmp_path / "parsed"
        (parsed_dir / "EU").mkdir(parents=True)
        (parsed_dir / "US_NPR_2026").mkdir(parents=True)
        (parsed_dir / "EU" / "market-risk.jsonl").write_text(
            json.dumps(
                {
                    "node_id": "EU:A",
                    "heading_label": "Article A",
                    "source": {"url": "https://eu/a"},
                }
            )
            + "\n",
            encoding="utf-8",
        )
        (parsed_dir / "US_NPR_2026" / "market-risk.jsonl").write_text(
            json.dumps(
                {
                    "node_id": "US:1",
                    "heading_label": "§__.1",
                    "source": {"url": "https://us/1"},
                }
            )
            + "\n",
            encoding="utf-8",
        )

        # Alignments dir
        align_dir = tmp_path / "alignments"
        align_dir.mkdir()
        (align_dir / "EU_vs_US_NPR_2026.jsonl").write_text(
            json.dumps(
                {
                    "anchor_doc_id": "EU",
                    "anchor_node_id": "EU:A",
                    "candidate_doc_id": "US_NPR_2026",
                    "candidate_node_id": "US:1",
                    "explanation": "",
                    "hash": "sha256:" + "1" * 64,
                    "method": "align.lexical.v1",
                    "rank": 1,
                    "relation": "partial",
                    "score": 1.0,
                    "source_hashes": {"anchor": "x", "candidate": "y"},
                }
            )
            + "\n",
            encoding="utf-8",
        )

        result = render_report(
            report_name="eu_vs_us2026",
            reports_dir=reports_dir,
            parsed_dir=parsed_dir,
            align_dir=align_dir,
        )
        assert result.card_count == 1
        assert result.pair_count == 1
        assert result.markdown_path.exists()
        assert result.html_path.exists()
        assert result.appendix_path.exists()
        assert "Scope and approaches" in result.markdown_path.read_text(encoding="utf-8")
        assert "<a href=\"https://eu/a\">" in result.html_path.read_text(encoding="utf-8")
        assert "https://us/1" in result.appendix_path.read_text(encoding="utf-8")


class TestLoadCards:
    def test_round_trips_validated_cards(self, tmp_path: Path) -> None:
        card = _card(card_id="c1", cluster="scope-and-approaches")
        path = tmp_path / "cards.jsonl"
        path.write_text(card.model_dump_json() + "\n", encoding="utf-8")
        loaded = load_cards(path)
        assert len(loaded) == 1
        assert loaded[0].card_id == "c1"

    def test_missing_file_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            render_report(
                report_name="eu_vs_us2026",
                reports_dir=tmp_path,
                parsed_dir=tmp_path,
                align_dir=tmp_path,
            )
