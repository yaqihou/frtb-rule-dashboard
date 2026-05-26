"""Deterministic dictionary triage stage.

Stage A of the two-stage dictionary pipeline introduced in sprint
`workspace/2026-05-24-llm-dictionary-extraction/`. Reads parsed + enriched
JSONL for each in-scope document and emits a deterministic candidate set
suitable for downstream LLM review by the ingestion orchestrator.

Pure-Python and reproducible. The only non-deterministic-looking dependency is
spaCy's `en_core_web_sm` for noun-chunk extraction; the model is pinned via
pyproject so `uv sync --frozen` produces identical outputs across machines.

This module performs no LLM inference. The LLM-driven Stage B lives in the
`frtb-dictionary-extraction` skill, not here.
"""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import click
import spacy
from spacy.language import Language

from frtb_align.common.io import read_jsonl, read_yaml_config, write_jsonl_atomic
from frtb_align.common.logging import configure_logging, stage_timer
from frtb_align.common.schema import (
    Candidate,
    CandidateEvidence,
    CandidateType,
    DroppedCandidate,
    EnrichedNode,
    Node,
    Scope,
)

STAGE_VERSION = "dictionary.triage.v1"

# Function-word stopword set per DR02 § Stage A bullet 4.
_STOPWORDS_RAW = (
    "the of a an and or to for in on by as is are be been have has had that "
    "this these those with from at not shall may will can do does did such "
    "where when which if so also only more less than then no all any each "
    "other same some but however accordingly additionally finally"
)
STOPWORDS: frozenset[str] = frozenset(_STOPWORDS_RAW.split())

# In-scope scopes for triage; commentary is non-normative and skipped.
IN_SCOPE: frozenset[str] = frozenset({"market-risk", "cva", "other"})

# Acronym pattern (2–6 uppercase letters, word-bounded).
ACRONYM_RE = re.compile(r"\b([A-Z]{2,6})\b")

# Acronym deny-lists. Surfaced by the Phase 3.5 dry-run (IR05): the bare
# acronym pattern over-captures credit ratings and ISO 4217 currency codes,
# both of which are not standalone FRTB defined terms. Filtered before the
# evidence floor and before reaching candidates.jsonl.
CREDIT_RATING_DENYLIST: frozenset[str] = frozenset({
    "AAA", "AA", "A",
    "BBB", "BB", "B",
    "CCC", "CC", "C",
    "D",
    # +/- and Moody's-style suffixed variants surface as separate tokens once
    # the punctuation is stripped by tokenization; the bare base codes are
    # what the acronym regex catches, so the base set is sufficient.
})
ISO_CURRENCY_DENYLIST: frozenset[str] = frozenset({
    # ISO 4217 codes that show up in FRTB rule text (MAR21, MAR50, etc.) as
    # reporting-currency enumerations rather than defined terms.
    "AUD", "BRL", "CAD", "CHF", "CNH", "CNY", "DKK", "EUR", "GBP", "HKD",
    "IDR", "INR", "JPY", "KRW", "MXN", "MYR", "NOK", "NZD", "PLN", "RUB",
    "SAR", "SEK", "SGD", "THB", "TRY", "TWD", "USD", "ZAR",
})
ACRONYM_DENYLIST: frozenset[str] = CREDIT_RATING_DENYLIST | ISO_CURRENCY_DENYLIST

# Noun-phrase filters added in Phase 3.5b (IR06). Reject phrases whose first
# token is digit-leading ("1 year", "2 percentage point") — these are numeric
# measurements, not terms — and phrases with inconsistent capitalization
# across tokens ("application Banks"), which are usually parse artefacts
# rather than real noun phrases (real noun phrases are either all lowercase
# or Title Case throughout, not mixed).
DIGIT_LEADING_RE = re.compile(r"^\d")


def _has_mixed_case_tokens(tokens: list[str]) -> bool:
    """True if tokens mix lowercase-leading and uppercase-leading words.

    Distinguishes "trading desk" (all lowercase, ok) and "Trading Desk"
    (all Title Case, ok) from "application Banks" (mixed, reject) and from
    intra-token camelCase like "riskWeight" (also reject).
    """
    starts_lower = [tok[0].islower() for tok in tokens if tok and tok[0].isalpha()]
    starts_upper = [tok[0].isupper() for tok in tokens if tok and tok[0].isalpha()]
    if any(starts_lower) and any(starts_upper):
        return True
    # Intra-token camelCase ("riskWeight").
    return any(re.search(r"[a-z][A-Z]", tok) for tok in tokens)

# Inline expansion patterns:
#   <Capitalized Phrase> (ACRONYM)
#   ACRONYM (<expansion phrase>)
EXPANSION_AFTER_RE = re.compile(
    r"\b((?:[A-Z][A-Za-z0-9-]*\s+){1,6}[A-Z][A-Za-z0-9-]*)\s+\(([A-Z]{2,6})\)"
)
EXPANSION_BEFORE_RE = re.compile(r"\b([A-Z]{2,6})\s+\(([^)]{3,80})\)")

# Sentence boundary clipping for evidence context.
SENTENCE_END_RE = re.compile(r"[.!?]\s+")

CONTEXT_WINDOW = 200
MAX_EVIDENCE = 5

# Singleton spaCy pipeline (NER off to keep noun_chunks deterministic + fast).
@lru_cache(maxsize=1)
def _nlp() -> Language:
    return spacy.load("en_core_web_sm", disable=["ner", "lemmatizer"])


# ---------------------------------------------------------------------------
# Internal records (not part of the public schema)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Occurrence:
    doc: str
    node_id: str
    context_before: str
    context_match: str
    context_after: str


@dataclass
class _CandidateAgg:
    surface: str
    candidate_type: CandidateType
    proposed_expansion: str | None = None
    docs: set[str] = field(default_factory=set)
    occurrences: list[_Occurrence] = field(default_factory=list)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


@click.command()
@click.option("--doc", "doc_id", required=False)
def main(doc_id: str | None = None) -> None:
    """Run triage for one doc or all docs found under enriched_dir."""
    run_id = configure_logging()
    config = read_yaml_config(Path("ingestion-pipeline/libs/frtb_align/config/pipeline.yaml"))
    paths = config["paths"]
    if not isinstance(paths, dict):
        raise TypeError("paths config must be a mapping")
    parsed_root = Path(str(paths["parsed_dir"]))
    enriched_root = Path(str(paths["enriched_dir"]))
    dictionary_root = Path(str(paths["dictionary_dir"]))

    docs = (
        [doc_id]
        if doc_id
        else sorted(path.name for path in enriched_root.iterdir() if path.is_dir())
    )
    for doc in docs:
        with stage_timer("dictionary-triage", run_id=run_id, doc_id=doc):
            kept, dropped = triage_doc(
                doc, parsed_root / doc, enriched_root / doc, dictionary_root / doc
            )
        click.echo(f"triaged {doc}: kept={kept} dropped={dropped}")


# ---------------------------------------------------------------------------
# Public triage entry point (callable from tests)
# ---------------------------------------------------------------------------


def triage_doc(
    doc_id: str,
    parsed_dir: Path,
    enriched_dir: Path,
    output_dir: Path,
) -> tuple[dict[str, int], dict[str, int]]:
    """Triage one document; return (kept_counts, dropped_counts) by candidate_type."""
    if not enriched_dir.exists():
        raise FileNotFoundError(f"enriched doc not found: {enriched_dir}")

    parsed_index = _load_parsed_text(parsed_dir) if parsed_dir.exists() else {}
    aggregates: dict[tuple[str, CandidateType], _CandidateAgg] = {}
    source_hashes: dict[str, str] = {}

    for jsonl_path in sorted(enriched_dir.glob("*.jsonl")):
        # Skip agent side-cars (semantic_enrichment*.jsonl) and out-of-scope.
        if "semantic_enrichment" in jsonl_path.name:
            continue
        scope = jsonl_path.stem
        if scope not in IN_SCOPE:
            continue
        source_hashes[scope] = _file_hash(jsonl_path)
        for row in read_jsonl(jsonl_path):
            enriched = EnrichedNode.model_validate(row)
            parsed_text = parsed_index.get(enriched.node_id, enriched.text_summary)
            _collect_from_node(enriched, parsed_text, aggregates)

    candidates, dropped = _finalize(doc_id, aggregates)

    _write_outputs(output_dir, doc_id, candidates, dropped, source_hashes)

    kept_counts = _count_by_type(c.candidate_type for c in candidates)
    dropped_counts = _count_by_type(d.candidate_type for d in dropped)
    return kept_counts, dropped_counts


# ---------------------------------------------------------------------------
# Candidate collection
# ---------------------------------------------------------------------------


def _load_parsed_text(parsed_dir: Path) -> dict[str, str]:
    """Map node_id -> full parsed text for evidence extraction."""
    index: dict[str, str] = {}
    for jsonl_path in sorted(parsed_dir.glob("*.jsonl")):
        for row in read_jsonl(jsonl_path):
            try:
                node = Node.model_validate(row)
            except Exception:
                continue
            if node.scope == Scope.COMMENTARY:
                continue
            text_parts = [node.heading or "", node.text]
            index[node.node_id] = " ".join(p for p in text_parts if p)
    return index


def _collect_from_node(
    enriched: EnrichedNode,
    parsed_text: str,
    aggregates: dict[tuple[str, CandidateType], _CandidateAgg],
) -> None:
    """Extract candidates from one enriched node and merge into aggregates."""
    doc = enriched.doc_id
    node_id = enriched.node_id
    summary = enriched.text_summary or ""

    # 1) Acronyms with optional inline expansion.
    seen_acronyms: dict[str, str | None] = {}
    for match in EXPANSION_AFTER_RE.finditer(parsed_text):
        expansion, acronym = match.group(1).strip(), match.group(2)
        if acronym in ACRONYM_DENYLIST:
            continue
        expansion = _trim_leading_stopwords(expansion)
        seen_acronyms.setdefault(acronym, expansion)
    for match in EXPANSION_BEFORE_RE.finditer(parsed_text):
        acronym, expansion = match.group(1), match.group(2).strip()
        if acronym in ACRONYM_DENYLIST:
            continue
        expansion = _trim_leading_stopwords(expansion)
        seen_acronyms.setdefault(acronym, expansion)
    # Bare acronym occurrences over summary + heading + definitions.
    acronym_haystack = " ".join(
        part for part in [summary, enriched.heading or "", *enriched.definitions] if part
    )
    for match in ACRONYM_RE.finditer(acronym_haystack):
        acronym = match.group(1)
        if acronym in ACRONYM_DENYLIST:
            continue
        seen_acronyms.setdefault(acronym, None)
    for acronym, expansion in seen_acronyms.items():
        key = (acronym.lower(), CandidateType.ACRONYM)
        agg = aggregates.setdefault(
            key,
            _CandidateAgg(surface=acronym, candidate_type=CandidateType.ACRONYM),
        )
        if expansion and not agg.proposed_expansion:
            agg.proposed_expansion = expansion
        agg.docs.add(doc)
        occ = _build_occurrence(doc, node_id, parsed_text, acronym)
        if occ is not None:
            agg.occurrences.append(occ)

    # 2) Defined-term capture: every non-empty definition entry.
    for definition in enriched.definitions:
        surface = definition.strip()
        if not surface:
            continue
        key = (surface.lower(), CandidateType.DEFINED_TERM)
        agg = aggregates.setdefault(
            key,
            _CandidateAgg(surface=surface, candidate_type=CandidateType.DEFINED_TERM),
        )
        agg.docs.add(doc)
        occ = _build_occurrence(doc, node_id, parsed_text, surface)
        if occ is not None:
            agg.occurrences.append(occ)

    # 3) Enrichment keywords.
    for keyword in enriched.keywords:
        surface = keyword.strip()
        if not surface or _is_stopword_only(surface):
            continue
        key = (surface.lower(), CandidateType.KEYWORD)
        agg = aggregates.setdefault(
            key,
            _CandidateAgg(surface=surface, candidate_type=CandidateType.KEYWORD),
        )
        agg.docs.add(doc)
        occ = _build_occurrence(doc, node_id, parsed_text, surface)
        if occ is not None:
            agg.occurrences.append(occ)

    # 4) Noun phrases from text_summary only.
    for phrase in _extract_noun_phrases(summary):
        key = (phrase.lower(), CandidateType.NOUN_PHRASE)
        agg = aggregates.setdefault(
            key,
            _CandidateAgg(surface=phrase, candidate_type=CandidateType.NOUN_PHRASE),
        )
        agg.docs.add(doc)
        occ = _build_occurrence(doc, node_id, parsed_text, phrase)
        if occ is not None:
            agg.occurrences.append(occ)


def _extract_noun_phrases(text: str) -> Iterator[str]:
    """spaCy noun_chunks filtered by 2–5 tokens and stopword constraints."""
    if not text.strip():
        return
    doc = _nlp()(text)
    for chunk in doc.noun_chunks:
        tokens = [t.text for t in chunk if not t.is_space and not t.is_punct]
        if not (2 <= len(tokens) <= 5):
            continue
        lowered = [t.lower() for t in tokens]
        if any(tok in STOPWORDS for tok in lowered):
            continue
        if lowered[0] in STOPWORDS or lowered[-1] in STOPWORDS:
            continue
        # Skip phrases with no alphabetic content.
        if not any(t.isalpha() for t in tokens):
            continue
        # Phase 3.5b (IR06): reject digit-leading and mixed-case phrases.
        if DIGIT_LEADING_RE.match(tokens[0]):
            continue
        if _has_mixed_case_tokens(tokens):
            continue
        yield " ".join(tokens)


def _is_stopword_only(surface: str) -> bool:
    tokens = surface.lower().split()
    return all(tok in STOPWORDS for tok in tokens)


def _trim_leading_stopwords(phrase: str) -> str:
    tokens = phrase.split()
    while tokens and tokens[0].lower() in STOPWORDS:
        tokens.pop(0)
    while tokens and tokens[-1].lower() in STOPWORDS:
        tokens.pop()
    return " ".join(tokens)


# ---------------------------------------------------------------------------
# Evidence extraction
# ---------------------------------------------------------------------------


def _build_occurrence(
    doc: str, node_id: str, text: str, needle: str
) -> _Occurrence | None:
    """Locate `needle` in `text` and capture ±CONTEXT_WINDOW chars clipped to sentence."""
    if not text or not needle:
        return None
    idx = text.lower().find(needle.lower())
    if idx < 0:
        # Acronym sourced from heading/definitions but absent from parsed text;
        # fall back to a synthetic occurrence with empty context windows so the
        # candidate is still counted.
        return _Occurrence(
            doc=doc,
            node_id=node_id,
            context_before="",
            context_match=needle,
            context_after="",
        )
    end = idx + len(needle)
    before = text[max(0, idx - CONTEXT_WINDOW) : idx]
    after = text[end : end + CONTEXT_WINDOW]
    before = _clip_to_sentence_left(before)
    after = _clip_to_sentence_right(after)
    return _Occurrence(
        doc=doc,
        node_id=node_id,
        context_before=before,
        context_match=text[idx:end],
        context_after=after,
    )


def _clip_to_sentence_left(window: str) -> str:
    matches = list(SENTENCE_END_RE.finditer(window))
    if not matches:
        return window.lstrip()
    last = matches[-1]
    return window[last.end() :].lstrip()


def _clip_to_sentence_right(window: str) -> str:
    match = SENTENCE_END_RE.search(window)
    if not match:
        return window.rstrip()
    return window[: match.end()].rstrip()


# ---------------------------------------------------------------------------
# Finalization: evidence floor, dedup, hashing
# ---------------------------------------------------------------------------


def _finalize(
    doc_id: str, aggregates: dict[tuple[str, CandidateType], _CandidateAgg]
) -> tuple[list[Candidate], list[DroppedCandidate]]:
    kept: list[Candidate] = []
    dropped: list[DroppedCandidate] = []

    # Deterministic order: by (candidate_type, normalized surface).
    for (_norm, _ctype), agg in sorted(
        aggregates.items(), key=lambda kv: (kv[0][1].value, kv[0][0])
    ):
        # Aggregate per-doc occurrence counts.
        per_doc_node_ids: dict[str, set[str]] = defaultdict(set)
        for occ in agg.occurrences:
            per_doc_node_ids[occ.doc].add(occ.node_id)
        occurrence_count = sum(len(nids) for nids in per_doc_node_ids.values())
        max_in_single_doc = max((len(nids) for nids in per_doc_node_ids.values()), default=0)

        # Evidence floor.
        passes_floor = (
            agg.candidate_type in {CandidateType.ACRONYM, CandidateType.DEFINED_TERM}
            or len(agg.docs) >= 2
            or max_in_single_doc >= 3
        )

        candidate_id = _candidate_id(agg.surface, agg.candidate_type)

        if not passes_floor:
            dropped.append(
                DroppedCandidate(
                    candidate_id=candidate_id,
                    surface=agg.surface,
                    candidate_type=agg.candidate_type,
                    docs=sorted(agg.docs),
                    occurrence_count=occurrence_count,
                    reason=(
                        f"below_evidence_floor: docs={len(agg.docs)} "
                        f"max_in_single_doc={max_in_single_doc}"
                    ),
                )
            )
            continue

        evidence, truncated = _select_evidence(agg.occurrences)
        candidate = Candidate(
            candidate_id=candidate_id,
            surface=agg.surface,
            candidate_type=agg.candidate_type,
            proposed_expansion=agg.proposed_expansion,
            docs=sorted(agg.docs),
            occurrence_count=occurrence_count,
            evidence=[
                CandidateEvidence(
                    doc=occ.doc,
                    node_id=occ.node_id,
                    context_before=occ.context_before,
                    context_match=occ.context_match,
                    context_after=occ.context_after,
                )
                for occ in evidence
            ],
            evidence_truncated=truncated,
            hash=_candidate_hash(candidate_id, agg, evidence),
        )
        kept.append(candidate)

    # Drop duplicate surfaces across candidate types: keep highest-priority type
    # (acronym > defined_term > keyword > noun_phrase).
    kept = _dedupe_across_types(kept)
    return kept, dropped


def _select_evidence(occurrences: list[_Occurrence]) -> tuple[list[_Occurrence], bool]:
    """Pick up to MAX_EVIDENCE deterministically, prefer cross-doc coverage."""
    if not occurrences:
        return [], False
    # Deduplicate by (doc, node_id, context_match).
    seen: set[tuple[str, str, str]] = set()
    unique: list[_Occurrence] = []
    for occ in occurrences:
        key = (occ.doc, occ.node_id, occ.context_match)
        if key in seen:
            continue
        seen.add(key)
        unique.append(occ)
    # Deterministic order: by doc then node_id.
    unique.sort(key=lambda o: (o.doc, o.node_id))
    # Round-robin across docs to maximize cross-doc coverage.
    by_doc: dict[str, list[_Occurrence]] = defaultdict(list)
    for occ in unique:
        by_doc[occ.doc].append(occ)
    selected: list[_Occurrence] = []
    while len(selected) < MAX_EVIDENCE and any(by_doc.values()):
        for doc in sorted(by_doc):
            if not by_doc[doc]:
                continue
            selected.append(by_doc[doc].pop(0))
            if len(selected) >= MAX_EVIDENCE:
                break
    truncated = len(unique) > len(selected)
    return selected, truncated


def _dedupe_across_types(candidates: list[Candidate]) -> list[Candidate]:
    priority = {
        CandidateType.ACRONYM: 0,
        CandidateType.DEFINED_TERM: 1,
        CandidateType.KEYWORD: 2,
        CandidateType.NOUN_PHRASE: 3,
    }
    best: dict[str, Candidate] = {}
    for cand in candidates:
        key = cand.surface.lower()
        existing = best.get(key)
        if existing is None or priority[cand.candidate_type] < priority[existing.candidate_type]:
            best[key] = cand
    return sorted(
        best.values(),
        key=lambda c: (c.candidate_type.value, c.surface.lower()),
    )


# ---------------------------------------------------------------------------
# Hashing helpers
# ---------------------------------------------------------------------------


def _candidate_id(surface: str, candidate_type: CandidateType) -> str:
    digest = sha256(f"{candidate_type.value}|{surface.lower()}".encode()).hexdigest()
    return digest[:16]


def _candidate_hash(
    candidate_id: str, agg: _CandidateAgg, evidence: list[_Occurrence]
) -> str:
    payload = {
        "id": candidate_id,
        "surface": agg.surface,
        "type": agg.candidate_type.value,
        "expansion": agg.proposed_expansion,
        "docs": sorted(agg.docs),
        "evidence": [
            (occ.doc, occ.node_id, occ.context_match) for occ in evidence
        ],
        "stage": STAGE_VERSION,
    }
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return "sha256:" + sha256(blob.encode()).hexdigest()


def _file_hash(path: Path) -> str:
    return "sha256:" + sha256(path.read_bytes()).hexdigest()


def _count_by_type(types: Iterable[CandidateType]) -> dict[str, int]:
    counter: Counter[str] = Counter(t.value for t in types)
    return dict(sorted(counter.items()))


# ---------------------------------------------------------------------------
# Output writer
# ---------------------------------------------------------------------------


def _write_outputs(
    output_dir: Path,
    doc_id: str,
    candidates: list[Candidate],
    dropped: list[DroppedCandidate],
    source_hashes: dict[str, str],
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl_atomic(output_dir / "candidates.jsonl", candidates)
    write_jsonl_atomic(output_dir / "candidates_dropped.jsonl", dropped)
    index = {
        "doc_id": doc_id,
        "kept_counts": _count_by_type(c.candidate_type for c in candidates),
        "dropped_counts": _count_by_type(d.candidate_type for d in dropped),
        "source_hashes": dict(sorted(source_hashes.items())),
        "stage_version": STAGE_VERSION,
        "generated_at": datetime.now(UTC).isoformat(),
    }
    (output_dir / "candidates_index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
