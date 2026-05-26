from __future__ import annotations

import re
from collections import Counter

TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]{2,}")
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
DEFINITION_RE = re.compile(
    r"(?:[\"\u201c\u201d]([^\"\u201c\u201d]{3,80})[\"\u201c\u201d]\s+"
    r"(?:means|refers to|has the same meaning)|\b([A-Z][A-Za-z -]{3,80})\s+means\b)",
    re.IGNORECASE,
)
OBLIGATION_RE = re.compile(r"\b(shall|must|required|requirement|may not|must not)\b", re.IGNORECASE)
CHAPTER_RE = re.compile(r"\b(MAR\d{2})\b")

STOPWORDS: set[str] = {
    "about",
    "above",
    "after",
    "against",
    "also",
    "and",
    "any",
    "are",
    "bank",
    "banking",
    "been",
    "being",
    "between",
    "capital",
    "could",
    "each",
    "from",
    "has",
    "have",
    "into",
    "its",
    "may",
    "must",
    "not",
    "paragraph",
    "part",
    "risk",
    "section",
    "shall",
    "such",
    "that",
    "the",
    "their",
    "this",
    "under",
    "with",
    "would",
}


def tokenize(text: str) -> list[str]:
    return [token.lower() for token in TOKEN_RE.findall(text)]


def keyword_list(text: str, max_keywords: int = 10) -> list[str]:
    counts = Counter(token for token in tokenize(text) if token not in STOPWORDS)
    return [token for token, _count in counts.most_common(max_keywords)]


def summarize_text(text: str, max_chars: int = 320) -> str:
    clean = " ".join(text.split())
    if len(clean) <= max_chars:
        return clean
    sentences = SENTENCE_RE.split(clean)
    summary = ""
    for sentence in sentences:
        if not sentence:
            continue
        candidate = f"{summary} {sentence}".strip()
        if len(candidate) > max_chars:
            break
        summary = candidate
    return summary or clean[: max_chars - 1].rstrip() + "..."


def obligation_sentences(text: str, max_items: int = 5) -> list[str]:
    items: list[str] = []
    for sentence in SENTENCE_RE.split(" ".join(text.split())):
        if OBLIGATION_RE.search(sentence):
            items.append(summarize_text(sentence, 220))
        if len(items) >= max_items:
            break
    return items


def definition_terms(text: str) -> list[str]:
    terms: set[str] = set()
    for match in DEFINITION_RE.finditer(text):
        term = match.group(1) or match.group(2) or ""
        normalized = " ".join(term.split()).strip(" .;:")
        if normalized:
            terms.add(normalized)
    return sorted(terms, key=str.lower)


def chapter_key(node_id: str) -> str:
    match = CHAPTER_RE.search(node_id)
    return match.group(1) if match else "UNKNOWN"
