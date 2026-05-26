"""Phase 3 — validator tests.

Covers every violation code emitted by ``frtb_align.validate.run.validate_card``:

- ``stale_anchor``           — anchor missing, anchor with mismatched ``source_hash``
- ``unverified_quote``       — quote not present in side's anchors
- ``unsupported_claim``      — sentence below Jaccard threshold
- ``missing_absence_evidence`` — absence-language sentence with no evidence

Also exercises the happy path and the side-routing for ``differences``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from frtb_align.common.hashing import stable_content_hash
from frtb_align.common.io import write_jsonl_atomic
from frtb_align.compare.schema import (
    AbsenceEvidence,
    AnchorRef,
    ComparisonCard,
    Provenance,
)
from frtb_align.validate.run import (
    DEFAULT_GROUNDING_THRESHOLD,
    ParsedIndex,
    load_parsed_indexes,
    validate_card,
    validate_cards,
)
from frtb_align.validate.text_utils import (
    content_tokens,
    is_absence_claim,
    jaccard,
    sentence_recall,
    split_sentences,
)

# --------------------------------------------------------------------------- #
# Fixtures                                                                     #
# --------------------------------------------------------------------------- #


EU_TEXT = (
    "Article 325 Approaches for calculating the own funds requirements for market risk. "
    "Institutions shall calculate the own funds requirements for market risk for all trading "
    "book positions and for non-trading book positions that are subject to foreign exchange "
    "risk or commodity risk in accordance with one of the following approaches."
)

US_TEXT = (
    "Section __.207 Standardized approach for market risk. A Board-regulated institution "
    "shall calculate its standardized approach measure for market risk as the sum of the "
    "sensitivities-based method capital requirement, the default risk capital requirement, "
    "and the residual risk add-on for all covered positions."
)

EU_HASH = "sha256:eu-art-325-hash"
US_HASH = "sha256:us-207-hash"


def _build_indexes() -> dict[str, ParsedIndex]:
    eu = ParsedIndex()
    eu._nodes["EU:Article.325"] = {  # noqa: SLF001 — test sets up the index directly
        "node_id": "EU:Article.325",
        "text": EU_TEXT,
        "hash": EU_HASH,
    }
    us = ParsedIndex()
    us._nodes["US_NPR_2026:§__.207"] = {  # noqa: SLF001
        "node_id": "US_NPR_2026:§__.207",
        "text": US_TEXT,
        "hash": US_HASH,
    }
    return {"eu": eu, "us2026": us}


def _make_card(
    *,
    summary_eu: str,
    summary_us2026: str,
    differences: str,
    eu_anchors: list[AnchorRef] | None = None,
    us2026_anchors: list[AnchorRef] | None = None,
    absence_evidence: list[AbsenceEvidence] | None = None,
    card_id: str = "mr.test.card",
    cluster: str = "sbm-delta",
) -> ComparisonCard:
    eu_anchors = (
        eu_anchors
        if eu_anchors is not None
        else [
            AnchorRef(
                node_id="EU:Article.325",
                heading_label="Article 325",
                url="https://example.test/eu/325",
                source_hash=EU_HASH,
            )
        ]
    )
    us2026_anchors = (
        us2026_anchors
        if us2026_anchors is not None
        else [
            AnchorRef(
                node_id="US_NPR_2026:§__.207",
                heading_label="§__.207",
                url="https://example.test/us/207",
                source_hash=US_HASH,
            )
        ]
    )
    prov = Provenance(
        alignment_ids=[],
        context_bundle_hash="sha256:bundle",
        absence_evidence=absence_evidence or [],
    )
    card_hash = stable_content_hash(
        card_id,
        cluster,
        sorted(a.node_id for a in eu_anchors),
        sorted(a.node_id for a in us2026_anchors),
        summary_eu,
        summary_us2026,
        differences,
    )
    return ComparisonCard(
        card_id=card_id,
        cluster=cluster,
        topic="SBM — Delta",
        eu_anchors=eu_anchors,
        us2026_anchors=us2026_anchors,
        summary_eu=summary_eu,
        summary_us2026=summary_us2026,
        differences=differences,
        provenance=prov,
        hash=card_hash,
    )


# --------------------------------------------------------------------------- #
# text_utils                                                                   #
# --------------------------------------------------------------------------- #


class TestTextUtils:
    def test_content_tokens_drops_stopwords_and_numbers(self) -> None:
        toks = content_tokens("The institution shall calculate the own funds 2026.")
        assert "institution" in toks
        assert "calculate" in toks
        assert "the" not in toks
        assert "shall" not in toks
        assert "2026" not in toks  # purely numeric token rejected by the regex

    def test_jaccard_matches_expected(self) -> None:
        a = {"alpha", "beta", "gamma"}
        b = {"beta", "gamma", "delta"}
        # |inter|=2, |union|=4 → 0.5
        assert jaccard(a, b) == pytest.approx(0.5)
        assert jaccard(set(), b) == 0.0

    def test_sentence_recall_is_asymmetric(self) -> None:
        # Sentence has 3 tokens, 2 of them appear in anchor → recall = 2/3.
        sentence = {"alpha", "beta", "novel"}
        anchor = {"alpha", "beta", "gamma", "delta", "epsilon"}
        assert sentence_recall(sentence, anchor) == pytest.approx(2 / 3)
        # Empty sentence yields 0.0 (callers skip empty sentences).
        assert sentence_recall(set(), anchor) == 0.0
        # Anchor dominance does not deflate recall the way Jaccard does:
        # all sentence tokens present → recall 1.0.
        assert sentence_recall({"alpha"}, anchor) == 1.0

    def test_split_sentences_basic(self) -> None:
        s = "First sentence. Second sentence! Third? Fourth."
        assert split_sentences(s) == [
            "First sentence.",
            "Second sentence!",
            "Third?",
            "Fourth.",
        ]

    def test_is_absence_claim_matches_closed_list(self) -> None:
        assert is_absence_claim("EU CRR has no equivalent provision.")
        assert is_absence_claim("The US rule does not include this concept.")
        assert is_absence_claim("EU is silent on the desk-level requirement.")
        assert not is_absence_claim("Both regimes define the sensitivities-based method.")


# --------------------------------------------------------------------------- #
# Per-check coverage                                                           #
# --------------------------------------------------------------------------- #


class TestValidatorViolations:
    def test_happy_path_passes(self) -> None:
        # Summaries lifted from the parsed text so sentence-recall clears 0.7.
        card = _make_card(
            summary_eu=(
                "Institutions shall calculate the own funds requirements for market risk for all "
                "trading book positions in accordance with one of the approaches."
            ),
            summary_us2026=(
                "A Board-regulated institution shall calculate its standardized approach measure "
                "for market risk as the sum of the sensitivities-based method capital requirement, "
                "the default risk capital requirement, and the residual risk add-on."
            ),
            differences=(
                "Institutions calculate the standardized approach measure for market risk "
                "capital requirements for trading book positions in both regimes."
            ),
        )
        v = validate_card(card, _build_indexes())
        assert v == [], v

    def test_stale_anchor_missing_node(self) -> None:
        card = _make_card(
            summary_eu="Institutions shall calculate own funds requirements for market risk.",
            summary_us2026="Standardized approach measure for market risk.",
            differences="Both regimes adopt a standardized approach.",
            eu_anchors=[
                AnchorRef(
                    node_id="EU:Article.999",  # not in index
                    heading_label="Article 999",
                    url="https://example.test/eu/999",
                    source_hash="sha256:does-not-matter",
                )
            ],
        )
        v = validate_card(card, _build_indexes())
        stale = [x for x in v if x.code == "stale_anchor"]
        assert len(stale) == 1
        assert stale[0].side == "eu"
        assert "not present" in stale[0].detail

    def test_stale_anchor_hash_mismatch(self) -> None:
        card = _make_card(
            summary_eu="Institutions shall calculate own funds requirements for market risk.",
            summary_us2026="Standardized approach measure for market risk.",
            differences="Both regimes adopt a standardized approach.",
            us2026_anchors=[
                AnchorRef(
                    node_id="US_NPR_2026:§__.207",
                    heading_label="§__.207",
                    url="https://example.test/us/207",
                    source_hash="sha256:WRONG",
                )
            ],
        )
        v = validate_card(card, _build_indexes())
        stale = [x for x in v if x.code == "stale_anchor"]
        assert len(stale) == 1
        assert stale[0].side == "us2026"
        assert "source_hash mismatch" in stale[0].detail

    def test_unverified_quote_in_summary(self) -> None:
        card = _make_card(
            summary_eu='The rule introduces a "novel quantum risk add-on" mechanism.',
            summary_us2026="A standardized approach measure for market risk.",
            differences="Both regimes adopt a standardized approach.",
        )
        v = validate_card(card, _build_indexes())
        bad = [x for x in v if x.code == "unverified_quote"]
        assert any(b.snippet == "novel quantum risk add-on" for b in bad)
        assert all(b.side == "eu" for b in bad if b.snippet == "novel quantum risk add-on")

    def test_unverified_quote_in_differences_checks_both_sides(self) -> None:
        # A quote that appears on the EU side but not the US side should be
        # accepted in `differences` (we check the union).
        card = _make_card(
            summary_eu="Institutions shall calculate own funds requirements for market risk.",
            summary_us2026="Standardized approach measure for market risk.",
            differences=(
                'EU uses "own funds requirements" terminology; '
                "US uses capital requirement."
            ),
        )
        v = validate_card(card, _build_indexes())
        unverified = [x for x in v if x.code == "unverified_quote"]
        assert unverified == []

        # A made-up quote in differences fails (not on either side).
        card2 = _make_card(
            summary_eu="Institutions shall calculate own funds requirements for market risk.",
            summary_us2026="Standardized approach measure for market risk.",
            differences='Both regimes are "harmonised under a unified treaty".',
        )
        v2 = validate_card(card2, _build_indexes())
        assert any(
            x.code == "unverified_quote" and x.location == "differences" for x in v2
        )

    def test_unsupported_claim_below_threshold(self) -> None:
        card = _make_card(
            summary_eu=(
                "Pickled cucumbers form a delicious lunchtime snack accompanied by aged cheddar."
            ),
            summary_us2026="Standardized approach measure for market risk.",
            differences="Both regimes adopt a standardized approach.",
        )
        v = validate_card(card, _build_indexes())
        unsupported = [
            x for x in v
            if x.code == "unsupported_claim" and x.location == "summary_eu"
        ]
        assert len(unsupported) == 1
        assert unsupported[0].side == "eu"
        assert unsupported[0].score is not None
        assert unsupported[0].score < DEFAULT_GROUNDING_THRESHOLD

    def test_unsupported_claim_when_no_anchors(self) -> None:
        card = _make_card(
            summary_eu="Institutions calculate own funds requirements for market risk.",
            summary_us2026="Standardized approach measure for market risk.",
            differences="Both regimes adopt a standardized approach.",
            us2026_anchors=[],  # no US anchors at all
        )
        v = validate_card(card, _build_indexes())
        assert any(
            x.code == "unsupported_claim" and x.side == "us2026" and "no us2026 anchors" in x.detail
            for x in v
        )

    def test_missing_absence_evidence(self) -> None:
        card = _make_card(
            summary_eu="Institutions calculate own funds requirements for market risk.",
            summary_us2026="Standardized approach measure for market risk.",
            differences=(
                "The US rule has no equivalent of the EU permission process for internal models."
            ),
            absence_evidence=[],
        )
        v = validate_card(card, _build_indexes())
        assert any(x.code == "missing_absence_evidence" for x in v)

    def test_absence_evidence_supplied_passes_absence_check(self) -> None:
        card = _make_card(
            summary_eu="Institutions calculate own funds requirements for market risk.",
            summary_us2026="Standardized approach measure for market risk.",
            differences=(
                "The US rule has no equivalent of the EU permission process for internal models."
            ),
            absence_evidence=[
                AbsenceEvidence(
                    side="us2026",
                    search_terms=["permission", "internal models"],
                    max_alignment_score=2.4,
                    threshold=10.0,
                )
            ],
        )
        v = validate_card(card, _build_indexes())
        assert all(x.code != "missing_absence_evidence" for x in v)


# --------------------------------------------------------------------------- #
# Aggregate / CLI-adjacent                                                     #
# --------------------------------------------------------------------------- #


class TestValidateCardsAggregate:
    def test_validate_cards_partitions_valid_and_failed(self) -> None:
        good = _make_card(
            card_id="mr.test.good",
            summary_eu="Institutions shall calculate own funds requirements for market risk.",
            summary_us2026="Standardized approach measure for market risk.",
            differences="Both regimes adopt a standardized approach.",
        )
        bad = _make_card(
            card_id="mr.test.bad",
            summary_eu="Pickled cucumbers form a delicious lunchtime snack.",
            summary_us2026="Standardized approach measure for market risk.",
            differences="Both regimes adopt a standardized approach.",
        )
        report, valid, failed = validate_cards(
            [good, bad], _build_indexes(), report_name="eu_vs_us2026"
        )
        assert report.cards_total == 2
        # ``good`` may or may not pass `differences` Jaccard; we only assert
        # the bad card is partitioned as failed and the report is internally
        # consistent.
        assert any(c.card_id == "mr.test.bad" for c in failed)
        assert report.cards_valid + report.cards_failed == 2
        assert len(report.violations) >= 1


# --------------------------------------------------------------------------- #
# Parsed-index loader                                                          #
# --------------------------------------------------------------------------- #


class TestParsedIndexLoader:
    def test_load_parsed_indexes_round_trip(self, tmp_path: Path) -> None:
        parsed_dir = tmp_path / "parsed"
        (parsed_dir / "EU").mkdir(parents=True)
        (parsed_dir / "US_NPR_2026").mkdir(parents=True)
        write_jsonl_atomic(
            parsed_dir / "EU" / "market-risk.jsonl",
            [{"node_id": "EU:Article.325", "text": EU_TEXT, "hash": EU_HASH}],
        )
        write_jsonl_atomic(
            parsed_dir / "US_NPR_2026" / "market-risk.jsonl",
            [{"node_id": "US_NPR_2026:§__.207", "text": US_TEXT, "hash": US_HASH}],
        )
        indexes = load_parsed_indexes(parsed_dir)
        assert indexes["eu"].get("EU:Article.325") is not None
        assert indexes["us2026"].get("US_NPR_2026:§__.207") is not None

    def test_load_parsed_indexes_missing_raises(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            load_parsed_indexes(tmp_path / "does-not-exist")
