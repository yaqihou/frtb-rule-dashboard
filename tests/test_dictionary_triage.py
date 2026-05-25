from __future__ import annotations

import json
from pathlib import Path

import pytest

from frtb_align.common.schema import (
    Candidate,
    CandidateType,
    DroppedCandidate,
    EnrichedNode,
    Scope,
)
from frtb_align.dictionary import triage


def _make_enriched(
    node_id: str,
    text_summary: str,
    *,
    doc_id: str = "BCBS",
    scope: Scope = Scope.MARKET_RISK,
    keywords: list[str] | None = None,
    definitions: list[str] | None = None,
    heading: str | None = None,
) -> EnrichedNode:
    return EnrichedNode(
        doc_id=doc_id,
        scope=scope,
        node_id=node_id,
        node_kind="paragraph",  # type: ignore[arg-type]
        heading=heading,
        text_summary=text_summary,
        keywords=keywords or [],
        obligations=[],
        definitions=definitions or [],
        source_hash="src",
        hash="h",
    )


def test_stopwords_reject_function_word_phrases() -> None:
    phrases = list(triage._extract_noun_phrases("The bank shall calculate the capital."))
    # 'the bank', 'the capital' must be rejected because they start with a stopword.
    assert all("the" not in p.lower().split()[0] for p in phrases)


def test_noun_phrase_filters_length_and_alpha() -> None:
    phrases = list(triage._extract_noun_phrases("modellable risk factor"))
    assert "modellable risk factor" in phrases


def test_acronym_extraction_with_inline_expansion(tmp_path: Path) -> None:
    enriched_dir = tmp_path / "enriched" / "TESTDOC"
    enriched_dir.mkdir(parents=True)
    parsed_dir = tmp_path / "parsed" / "TESTDOC"
    parsed_dir.mkdir(parents=True)

    nodes = [
        _make_enriched(
            "n1",
            "The Expected Shortfall (ES) is computed.",
            doc_id="TESTDOC",
            keywords=["expected shortfall"],
        ),
        _make_enriched(
            "n2",
            "ES under the IMA must be reported.",
            doc_id="TESTDOC",
            keywords=["expected shortfall"],
        ),
    ]
    # Write parsed text containing the inline expansion verbatim.
    parsed_rows = [
        {
            "doc_id": "TESTDOC",
            "scope": "market-risk",
            "node_id": "n1",
            "path": ["n1"],
            "node_kind": "paragraph",
            "heading": None,
            "heading_label": None,
            "text": "The Expected Shortfall (ES) is computed for each desk.",
            "tables": [],
            "formulas": [],
            "footnotes": [],
            "cross_refs": [],
            "source": {
                "file": "x",
                "anchor": "a",
                "url": "u",
                "url_granularity": "paragraph",
            },
            "hash": "h1",
        },
        {
            "doc_id": "TESTDOC",
            "scope": "market-risk",
            "node_id": "n2",
            "path": ["n2"],
            "node_kind": "paragraph",
            "heading": None,
            "heading_label": None,
            "text": "ES under the IMA must be reported.",
            "tables": [],
            "formulas": [],
            "footnotes": [],
            "cross_refs": [],
            "source": {
                "file": "x",
                "anchor": "a",
                "url": "u",
                "url_granularity": "paragraph",
            },
            "hash": "h2",
        },
    ]
    (parsed_dir / "market-risk.jsonl").write_text(
        "\n".join(json.dumps(r) for r in parsed_rows) + "\n", encoding="utf-8"
    )
    (enriched_dir / "market-risk.jsonl").write_text(
        "\n".join(n.model_dump_json() for n in nodes) + "\n", encoding="utf-8"
    )

    output_dir = tmp_path / "dictionary" / "TESTDOC"
    kept, dropped = triage.triage_doc(
        "TESTDOC", parsed_dir, enriched_dir, output_dir
    )

    rows = [json.loads(line) for line in (output_dir / "candidates.jsonl").read_text().splitlines()]
    surfaces = {r["surface"]: r for r in rows}

    # ES and IMA should both be kept as acronyms (acronyms always pass the floor).
    assert "ES" in surfaces
    assert surfaces["ES"]["candidate_type"] == "acronym"
    assert surfaces["ES"]["proposed_expansion"] == "Expected Shortfall"
    assert "IMA" in surfaces
    # Counts dict is keyed by candidate_type.
    assert kept.get("acronym", 0) >= 2
    assert isinstance(dropped, dict)


def test_evidence_floor_drops_singletons(tmp_path: Path) -> None:
    enriched_dir = tmp_path / "enriched" / "DOC"
    enriched_dir.mkdir(parents=True)
    parsed_dir = tmp_path / "parsed" / "DOC"
    parsed_dir.mkdir(parents=True)

    # A single occurrence of a rare noun phrase in one doc, no cross-doc support.
    node = _make_enriched(
        "n1",
        "The unique idiosyncratic phrase appears here once.",
        doc_id="DOC",
        keywords=["unique idiosyncratic phrase"],
    )
    (enriched_dir / "market-risk.jsonl").write_text(
        node.model_dump_json() + "\n", encoding="utf-8"
    )

    output_dir = tmp_path / "dictionary" / "DOC"
    triage.triage_doc("DOC", parsed_dir, enriched_dir, output_dir)

    kept = [
        json.loads(line) for line in (output_dir / "candidates.jsonl").read_text().splitlines()
    ]
    dropped = [
        json.loads(line)
        for line in (output_dir / "candidates_dropped.jsonl").read_text().splitlines()
    ]
    # The noun_phrase/keyword candidate should be dropped (single occurrence, single doc).
    assert all(c["candidate_type"] not in {"keyword", "noun_phrase"} for c in kept)
    assert any(d["surface"] == "unique idiosyncratic phrase" for d in dropped)


def test_defined_term_always_passes_floor(tmp_path: Path) -> None:
    enriched_dir = tmp_path / "enriched" / "DOC"
    enriched_dir.mkdir(parents=True)
    parsed_dir = tmp_path / "parsed" / "DOC"
    parsed_dir.mkdir(parents=True)

    node = _make_enriched(
        "n1",
        "Some clause here.",
        doc_id="DOC",
        definitions=["modellable risk factor"],
    )
    (enriched_dir / "market-risk.jsonl").write_text(
        node.model_dump_json() + "\n", encoding="utf-8"
    )

    output_dir = tmp_path / "dictionary" / "DOC"
    triage.triage_doc("DOC", parsed_dir, enriched_dir, output_dir)

    kept = [
        json.loads(line) for line in (output_dir / "candidates.jsonl").read_text().splitlines()
    ]
    surfaces = {c["surface"]: c for c in kept}
    assert "modellable risk factor" in surfaces
    assert surfaces["modellable risk factor"]["candidate_type"] == "defined_term"


def test_triage_is_deterministic(tmp_path: Path) -> None:
    enriched_dir = tmp_path / "enriched" / "DOC"
    enriched_dir.mkdir(parents=True)
    parsed_dir = tmp_path / "parsed" / "DOC"
    parsed_dir.mkdir(parents=True)

    node = _make_enriched(
        "n1",
        "The CVA capital charge applies. Expected Shortfall (ES) is required.",
        doc_id="DOC",
        keywords=["cva capital charge"],
        definitions=["cva capital charge"],
    )
    (enriched_dir / "market-risk.jsonl").write_text(
        node.model_dump_json() + "\n", encoding="utf-8"
    )

    out1 = tmp_path / "run1"
    out2 = tmp_path / "run2"
    triage.triage_doc("DOC", parsed_dir, enriched_dir, out1)
    triage.triage_doc("DOC", parsed_dir, enriched_dir, out2)

    a = (out1 / "candidates.jsonl").read_text()
    b = (out2 / "candidates.jsonl").read_text()
    assert a == b


def test_validates_against_pydantic_schema(tmp_path: Path) -> None:
    """Generated candidates round-trip through Candidate/DroppedCandidate."""
    enriched_dir = tmp_path / "enriched" / "DOC"
    enriched_dir.mkdir(parents=True)
    parsed_dir = tmp_path / "parsed" / "DOC"
    parsed_dir.mkdir(parents=True)

    node = _make_enriched(
        "n1",
        "Default Risk Charge (DRC) requirements apply.",
        doc_id="DOC",
        definitions=["default risk charge"],
    )
    (enriched_dir / "market-risk.jsonl").write_text(
        node.model_dump_json() + "\n", encoding="utf-8"
    )
    out = tmp_path / "dictionary" / "DOC"
    triage.triage_doc("DOC", parsed_dir, enriched_dir, out)

    for line in (out / "candidates.jsonl").read_text().splitlines():
        Candidate.model_validate(json.loads(line))
    for line in (out / "candidates_dropped.jsonl").read_text().splitlines():
        DroppedCandidate.model_validate(json.loads(line))


def test_commentary_scope_is_skipped(tmp_path: Path) -> None:
    enriched_dir = tmp_path / "enriched" / "DOC"
    enriched_dir.mkdir(parents=True)
    parsed_dir = tmp_path / "parsed" / "DOC"
    parsed_dir.mkdir(parents=True)

    node = _make_enriched(
        "n1",
        "Commentary preamble TEXT only.",
        doc_id="DOC",
        scope=Scope.COMMENTARY,
        definitions=["preamble term"],
    )
    (enriched_dir / "commentary.jsonl").write_text(
        node.model_dump_json() + "\n", encoding="utf-8"
    )
    out = tmp_path / "dictionary" / "DOC"
    kept, dropped = triage.triage_doc("DOC", parsed_dir, enriched_dir, out)
    assert kept == {}
    assert dropped == {}


def test_unused_candidate_type_enum_round_trips() -> None:
    # Sanity: enum is reachable through both string and enum forms.
    assert CandidateType("acronym") is CandidateType.ACRONYM


@pytest.mark.parametrize(
    "text,expected_in",
    [
        ("trading desk", "trading desk"),
        ("liquidity horizon", "liquidity horizon"),
    ],
)
def test_noun_phrase_extraction_smoke(text: str, expected_in: str) -> None:
    assert expected_in in list(triage._extract_noun_phrases(text))


# ---------------------------------------------------------------------------
# Phase 3.5b filters (IR06): acronym deny-list + noun-phrase digit/camelCase.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("rating", ["AAA", "AA", "BBB", "CCC", "D"])
def test_acronym_denylist_drops_credit_ratings(tmp_path: Path, rating: str) -> None:
    enriched_dir = tmp_path / "enriched" / "DOC"
    enriched_dir.mkdir(parents=True)
    parsed_dir = tmp_path / "parsed" / "DOC"
    parsed_dir.mkdir(parents=True)
    node = _make_enriched(
        "n1",
        f"Issuers rated {rating} receive a lower risk weight under MAR21.",
        doc_id="DOC",
    )
    (enriched_dir / "market-risk.jsonl").write_text(
        node.model_dump_json() + "\n", encoding="utf-8"
    )
    out = tmp_path / "dictionary" / "DOC"
    triage.triage_doc("DOC", parsed_dir, enriched_dir, out)
    kept = [
        Candidate.model_validate(json.loads(line))
        for line in (out / "candidates.jsonl").read_text().splitlines()
    ]
    assert not any(c.surface == rating for c in kept)


@pytest.mark.parametrize("currency", ["AUD", "USD", "EUR", "JPY", "CAD"])
def test_acronym_denylist_drops_iso_currencies(tmp_path: Path, currency: str) -> None:
    enriched_dir = tmp_path / "enriched" / "DOC"
    enriched_dir.mkdir(parents=True)
    parsed_dir = tmp_path / "parsed" / "DOC"
    parsed_dir.mkdir(parents=True)
    node = _make_enriched(
        "n1",
        f"The bucket includes USD, EUR, GBP, {currency}, CAD, SEK or JPY interest-rate factors.",
        doc_id="DOC",
    )
    (enriched_dir / "market-risk.jsonl").write_text(
        node.model_dump_json() + "\n", encoding="utf-8"
    )
    out = tmp_path / "dictionary" / "DOC"
    triage.triage_doc("DOC", parsed_dir, enriched_dir, out)
    kept = [
        Candidate.model_validate(json.loads(line))
        for line in (out / "candidates.jsonl").read_text().splitlines()
    ]
    assert not any(c.surface == currency for c in kept)


def test_acronym_denylist_does_not_drop_real_terms() -> None:
    # Regression guard: ensure the deny-list isn't accidentally over-broad.
    for term in ("ACR", "APL", "HPL", "ES", "DRC", "GIRR", "FRTB", "PLA"):
        assert term not in triage.ACRONYM_DENYLIST


def test_noun_phrase_filter_rejects_digit_leading() -> None:
    phrases = list(triage._extract_noun_phrases(
        "The bank uses 1 year holding period and 2 percentage point shocks."
    ))
    assert "1 year" not in phrases
    assert "2 percentage point" not in phrases


def test_noun_phrase_filter_rejects_camelcase_mid() -> None:
    phrases = list(triage._extract_noun_phrases("application Banks must hold capital."))
    assert "application Banks" not in phrases
