"""Validator core: load parsed corpora and check cards against the contract."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from frtb_align.common.io import read_jsonl
from frtb_align.compare.schema import AnchorRef, ComparisonCard
from frtb_align.validate.schema import ValidationReport, Violation
from frtb_align.validate.text_utils import (
    content_tokens,
    extract_quotes,
    is_absence_claim,
    normalise_for_quote_match,
    sentence_recall,
    split_sentences,
)

# Side <-> doc_id mapping for the eu_us2026 report. Kept local so other reports
# (future bilateral comparisons) can add their own mapping without touching
# this one.
SIDE_TO_DOC: dict[str, str] = {
    "eu": "EU",
    "us2026": "US_NPR_2026",
}

DEFAULT_PARSED_DIR = Path("data/parsed")
# Grounding threshold for ``sentence_recall``: fraction of a sentence's content
# tokens that must appear in the side's anchors. Asymmetric (recall-side),
# *not* symmetric Jaccard — see DR01 + IR04 deviation note.
DEFAULT_GROUNDING_THRESHOLD = 0.7


# --------------------------------------------------------------------------- #
# Parsed-corpus index                                                          #
# --------------------------------------------------------------------------- #


class ParsedIndex:
    """In-memory index of parsed nodes keyed by ``node_id``.

    Holds ``hash`` and ``text`` per node so the validator can audit anchor
    freshness and ground sentences against source text.
    """

    def __init__(self) -> None:
        self._nodes: dict[str, dict[str, Any]] = {}

    @classmethod
    def from_jsonl(cls, path: Path) -> ParsedIndex:
        idx = cls()
        for row in read_jsonl(path):
            nid = row.get("node_id")
            if isinstance(nid, str):
                idx._nodes[nid] = row
        return idx

    def get(self, node_id: str) -> dict[str, Any] | None:
        return self._nodes.get(node_id)


def load_parsed_indexes(
    parsed_dir: Path = DEFAULT_PARSED_DIR,
    sides: Iterable[str] = ("eu", "us2026"),
) -> dict[str, ParsedIndex]:
    """Load parsed market-risk JSONL for each side."""
    out: dict[str, ParsedIndex] = {}
    for side in sides:
        doc = SIDE_TO_DOC[side]
        path = parsed_dir / doc / "market-risk.jsonl"
        if not path.exists():
            raise FileNotFoundError(
                f"parsed corpus missing for side={side}: {path}; "
                "rerun `make parse DOC={doc}`".format(doc=doc)
            )
        out[side] = ParsedIndex.from_jsonl(path)
    return out


# --------------------------------------------------------------------------- #
# Per-check helpers                                                            #
# --------------------------------------------------------------------------- #


def _resolve_anchor_texts(
    anchors: list[AnchorRef], index: ParsedIndex
) -> tuple[list[str], list[tuple[int, AnchorRef, str]]]:
    """Return (text snippets used for grounding, stale-anchor descriptors).

    Stale-anchor descriptors carry ``(position, anchor_ref, reason)`` and are
    emitted as ``stale_anchor`` violations by the caller.
    """
    texts: list[str] = []
    stale: list[tuple[int, AnchorRef, str]] = []
    for i, anchor in enumerate(anchors):
        node = index.get(anchor.node_id)
        if node is None:
            stale.append((i, anchor, "node_id not present in parsed corpus"))
            continue
        if node.get("hash") != anchor.source_hash:
            stale.append(
                (
                    i,
                    anchor,
                    f"source_hash mismatch: card={anchor.source_hash} parsed={node.get('hash')}",
                )
            )
            # Still use the parsed text for grounding so we surface the most
            # informative downstream violations rather than cascading on the
            # first stale anchor.
        text = node.get("text") or ""
        if isinstance(text, str) and text:
            texts.append(text)
    return texts, stale


def _check_quotes(
    card: ComparisonCard,
    field: str,
    text: str,
    side: str,
    anchor_texts: list[str],
) -> list[Violation]:
    """Verbatim-quote rule. Quotes must appear in one of the anchor texts."""
    quotes = extract_quotes(text)
    if not quotes:
        return []
    haystacks = [normalise_for_quote_match(t) for t in anchor_texts]
    out: list[Violation] = []
    for q in quotes:
        needle = normalise_for_quote_match(q)
        if not needle:
            continue
        if not any(needle in h for h in haystacks):
            out.append(
                Violation(
                    card_id=card.card_id,
                    cluster=card.cluster,
                    code="unverified_quote",
                    side=side,  # type: ignore[arg-type]
                    location=field,
                    detail=(
                        f"quoted text not found in declared {side} anchors "
                        "(whitespace + punctuation normalised, case-insensitive)"
                    ),
                    snippet=q,
                )
            )
    return out


def _check_sentence_grounding(
    card: ComparisonCard,
    field: str,
    text: str,
    side: str,
    anchor_texts: list[str],
    threshold: float,
) -> list[Violation]:
    """Sentence-recall grounding for each sentence in ``text``.

    Recall = |sentence_tokens ∩ anchor_tokens| / |sentence_tokens|. A sentence
    passes when at least ``threshold`` of its content tokens appear in the
    side's anchors.
    """
    if not text.strip():
        return []
    if not anchor_texts:
        # No anchors to ground against. Emit one violation per sentence so the
        # writer can see exactly what is unsupported.
        return [
            Violation(
                card_id=card.card_id,
                cluster=card.cluster,
                code="unsupported_claim",
                side=side,  # type: ignore[arg-type]
                location=field,
                detail=f"no {side} anchors declared to ground this sentence",
                snippet=s,
                score=0.0,
            )
            for s in split_sentences(text)
        ]
    haystack_tokens: set[str] = set()
    for t in anchor_texts:
        haystack_tokens |= content_tokens(t)
    out: list[Violation] = []
    for sentence in split_sentences(text):
        s_tokens = content_tokens(sentence)
        if not s_tokens:
            continue
        score = sentence_recall(s_tokens, haystack_tokens)
        if score < threshold:
            out.append(
                Violation(
                    card_id=card.card_id,
                    cluster=card.cluster,
                    code="unsupported_claim",
                    side=side,  # type: ignore[arg-type]
                    location=field,
                    detail=(
                        f"sentence-recall {score:.3f} < threshold {threshold:.2f} "
                        f"against declared {side} anchors"
                    ),
                    snippet=sentence,
                    score=score,
                )
            )
    return out


def _check_absence_evidence(card: ComparisonCard) -> list[Violation]:
    """Sentences in ``differences`` using absence language must have evidence."""
    text = card.differences or ""
    if not text.strip():
        return []
    out: list[Violation] = []
    for sentence in split_sentences(text):
        if not is_absence_claim(sentence):
            continue
        # Heuristic: the side the claim is *about* is whichever side the
        # sentence mentions in conjunction with the absence pattern. We accept
        # either side's evidence as long as ``absence_evidence`` is non-empty.
        if not card.provenance.absence_evidence:
            out.append(
                Violation(
                    card_id=card.card_id,
                    cluster=card.cluster,
                    code="missing_absence_evidence",
                    side="n/a",
                    location="differences",
                    detail=(
                        "sentence asserts absence but provenance.absence_evidence is empty; "
                        "supply max_alignment_score < threshold for the affected side"
                    ),
                    snippet=sentence,
                )
            )
    return out


# --------------------------------------------------------------------------- #
# Public API                                                                   #
# --------------------------------------------------------------------------- #


def validate_card(
    card: ComparisonCard,
    indexes: dict[str, ParsedIndex],
    threshold: float = DEFAULT_GROUNDING_THRESHOLD,
) -> list[Violation]:
    """Run all checks on a single card and return violations (empty = pass)."""
    violations: list[Violation] = []

    # 1. Anchor existence + freshness, also build per-side anchor text.
    eu_texts, eu_stale = _resolve_anchor_texts(card.eu_anchors, indexes["eu"])
    us_texts, us_stale = _resolve_anchor_texts(card.us2026_anchors, indexes["us2026"])
    for pos, anchor, reason in eu_stale:
        violations.append(
            Violation(
                card_id=card.card_id,
                cluster=card.cluster,
                code="stale_anchor",
                side="eu",
                location=f"eu_anchors[{pos}]",
                detail=reason,
                snippet=anchor.node_id,
            )
        )
    for pos, anchor, reason in us_stale:
        violations.append(
            Violation(
                card_id=card.card_id,
                cluster=card.cluster,
                code="stale_anchor",
                side="us2026",
                location=f"us2026_anchors[{pos}]",
                detail=reason,
                snippet=anchor.node_id,
            )
        )

    # 2. Verbatim quotes.
    violations += _check_quotes(card, "summary_eu", card.summary_eu, "eu", eu_texts)
    violations += _check_quotes(card, "summary_us2026", card.summary_us2026, "us2026", us_texts)
    # ``differences`` may quote from either side; accept a quote found on
    # either side as valid.
    for q in extract_quotes(card.differences or ""):
        needle = normalise_for_quote_match(q)
        if not needle:
            continue
        all_haystacks = [
            normalise_for_quote_match(t) for t in (eu_texts + us_texts)
        ]
        if not any(needle in h for h in all_haystacks):
            violations.append(
                Violation(
                    card_id=card.card_id,
                    cluster=card.cluster,
                    code="unverified_quote",
                    side="both",
                    location="differences",
                    detail="quoted text not found in either side's declared anchors",
                    snippet=q,
                )
            )

    # 3. Sentence grounding (Jaccard, v1).
    violations += _check_sentence_grounding(
        card, "summary_eu", card.summary_eu, "eu", eu_texts, threshold
    )
    violations += _check_sentence_grounding(
        card, "summary_us2026", card.summary_us2026, "us2026", us_texts, threshold
    )
    # For ``differences`` we ground against the union of both sides' anchors,
    # because legitimate difference statements compare across sides.
    violations += _check_sentence_grounding(
        card,
        "differences",
        card.differences or "",
        "both",
        eu_texts + us_texts,
        threshold,
    )

    # 4. Absence-evidence symmetry.
    violations += _check_absence_evidence(card)

    return violations


def validate_cards(
    cards: Iterable[ComparisonCard],
    indexes: dict[str, ParsedIndex],
    report_name: str,
    threshold: float = DEFAULT_GROUNDING_THRESHOLD,
) -> tuple[ValidationReport, list[ComparisonCard], list[ComparisonCard]]:
    """Validate a stream of cards. Returns (report, valid_cards, failed_cards)."""
    valid: list[ComparisonCard] = []
    failed: list[ComparisonCard] = []
    all_violations: list[Violation] = []
    cards_list = list(cards)
    for card in cards_list:
        v = validate_card(card, indexes, threshold=threshold)
        if v:
            failed.append(card)
            all_violations.extend(v)
        else:
            valid.append(card)
    report = ValidationReport(
        report=report_name,
        cards_total=len(cards_list),
        cards_valid=len(valid),
        cards_failed=len(failed),
        violations=all_violations,
    )
    return report, valid, failed
