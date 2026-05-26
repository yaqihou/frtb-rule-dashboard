"""Pure-Python text normalisation and Jaccard scoring helpers.

Deterministic. No external dependencies beyond the standard library.
"""

from __future__ import annotations

import re
import unicodedata

# Conservative English stopword list. Kept small on purpose: regulatory text is
# dense and we want shared content words to drive overlap. Extend cautiously.
_STOPWORDS: frozenset[str] = frozenset(
    {
        "a", "an", "the",
        "and", "or", "but", "if", "then", "else",
        "of", "to", "in", "on", "for", "by", "as", "at", "with", "from",
        "is", "are", "was", "were", "be", "been", "being",
        "this", "that", "these", "those",
        "it", "its", "such", "any", "all", "no", "not",
        "shall", "may", "must", "will", "would", "should", "can", "could",
        "which", "who", "whom", "whose", "where", "when",
        "than", "also", "into", "out", "over", "under", "between",
        "i", "ii", "iii", "iv", "v",
    }
)


def normalise_whitespace(text: str) -> str:
    """Collapse runs of whitespace to single spaces and trim."""
    return re.sub(r"\s+", " ", text).strip()


def normalise_for_quote_match(text: str) -> str:
    """Aggressive normalisation for the verbatim-quote check.

    Lowercases, normalises unicode (NFKC), collapses whitespace, and replaces
    curly quotes / en-/em-dashes with ASCII so the agent's quotes match the
    parsed text even if either side used typographic punctuation.
    """
    t = unicodedata.normalize("NFKC", text).lower()
    t = (
        t.replace("\u2018", "'")
        .replace("\u2019", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2013", "-")
        .replace("\u2014", "-")
    )
    return normalise_whitespace(t)


_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9_\-§]*")


def content_tokens(text: str) -> set[str]:
    """Lowercased content tokens with stopwords removed.

    Tokens are sequences of letters/digits/underscore/hyphen/section marker
    starting with a letter. Pure-numeric tokens (e.g. paragraph numbers) are
    intentionally dropped because they tend to add noise in Jaccard.
    """
    lowered = normalise_for_quote_match(text)
    return {tok for tok in _WORD_RE.findall(lowered) if tok not in _STOPWORDS}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    union = len(a | b)
    if union == 0:
        return 0.0
    return inter / union


def sentence_recall(sentence_tokens: set[str], anchor_tokens: set[str]) -> float:
    """Fraction of the sentence's content tokens that appear in the anchors.

    This is the asymmetric grounding metric used by ``_check_sentence_grounding``.
    Symmetric Jaccard is unsuitable because anchor token-sets dominate sentence
    token-sets, which drives Jaccard near zero even when the anchor fully
    covers the claim. See DR01 / IR04 deviation note.

    Returns 0.0 if the sentence has no content tokens (callers skip those).
    """
    if not sentence_tokens:
        return 0.0
    return len(sentence_tokens & anchor_tokens) / len(sentence_tokens)


# Sentence splitter. Conservative: splits on ., ?, ! followed by whitespace or
# end of string; preserves abbreviations only minimally because regulatory text
# uses few of them. Returns trimmed non-empty sentences.
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"\(§])")


def split_sentences(text: str) -> list[str]:
    text = normalise_whitespace(text)
    if not text:
        return []
    parts = _SENTENCE_SPLIT_RE.split(text)
    return [p.strip() for p in parts if p.strip()]


# Closed list of absence-language patterns. Matched case-insensitively as
# substrings of the normalised sentence.
_ABSENCE_PATTERNS: tuple[str, ...] = (
    "no equivalent",
    "no corresponding",
    "not present",
    "not included",
    "not specified",
    "not addressed",
    "not defined",
    "no analogue",
    "no analog",
    "absent from",
    "is absent",
    "are absent",
    "does not",
    "do not",
    "has no",
    "have no",
    "lacks",
    "lacking",
    "omits",
    "omitted",
    "silent on",
    "is silent",
)


def is_absence_claim(sentence: str) -> bool:
    s = normalise_for_quote_match(sentence)
    return any(p in s for p in _ABSENCE_PATTERNS)


# Extract every ASCII-double-quoted span from a string. Curly quotes are
# normalised to ASCII by ``normalise_for_quote_match`` so they are caught too,
# but the writer SKILL mandates ASCII quotes in source; this regex matches the
# raw text to surface accurate location info in violations.
_QUOTE_RE = re.compile(r"\"([^\"\n]+)\"")


def extract_quotes(text: str) -> list[str]:
    return [m.group(1) for m in _QUOTE_RE.finditer(text)]
