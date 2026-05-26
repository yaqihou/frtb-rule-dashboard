from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Scope(StrEnum):
    MARKET_RISK = "market-risk"
    CVA = "cva"
    OTHER = "other"
    COMMENTARY = "commentary"


class NodeKind(StrEnum):
    CHAPTER = "chapter"
    SECTION = "section"
    PARAGRAPH = "paragraph"
    SUB_PARAGRAPH = "sub-paragraph"
    TABLE = "table"
    FORMULA = "formula"
    FOOTNOTE = "footnote"
    FAQ = "faq"


class UrlGranularity(StrEnum):
    PARAGRAPH = "paragraph"
    SECTION = "section"
    CHAPTER = "chapter"


class Source(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: str
    anchor: str
    url: str
    url_granularity: UrlGranularity
    retrieved_at: str | None = None
    char_span: tuple[int, int] | None = None


class Table(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rows: list[list[str]]
    markdown: str
    kind: Literal["data", "layout"] = "data"


class Formula(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["mathml", "image"]
    content: str | None = None
    gid: str | None = None
    image_path: str | None = None


class Footnote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    footnote_id: str
    marker: str
    text: str | None = None
    href: str | None = None


class Node(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    scope: Scope
    node_id: str
    path: list[str]
    node_kind: NodeKind
    heading: str | None = None
    heading_label: str | None = None
    text: str
    tables: list[Table] = Field(default_factory=list)
    formulas: list[Formula] = Field(default_factory=list)
    footnotes: list[Footnote] = Field(default_factory=list)
    cross_refs: list[str] = Field(default_factory=list)
    source: Source
    hash: str
    parent_node_id: str | None = None


class ParseIndex(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    scope_counts: dict[str, int]
    chapter_tree: dict[str, Any]
    hash_manifest: dict[str, str]
    parser_version: str
    generated_at: str


class EnrichedNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    scope: Scope
    node_id: str
    node_kind: NodeKind
    heading: str | None = None
    text_summary: str
    keywords: list[str] = Field(default_factory=list)
    obligations: list[str] = Field(default_factory=list)
    definitions: list[str] = Field(default_factory=list)
    source_hash: str
    hash: str


class AlignmentRelation(StrEnum):
    EQUIVALENT = "equivalent"
    RELATED = "related"
    PARTIAL = "partial"
    NO_MATCH = "no_match"
    UNMATCHED_CANDIDATE = "unmatched_candidate"


class AlignmentRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    anchor_doc_id: str
    anchor_node_id: str | None = None
    candidate_doc_id: str
    candidate_node_id: str
    rank: int
    score: float
    relation: AlignmentRelation
    method: str
    explanation: str
    source_hashes: dict[str, str]
    hash: str


class ProgressiveRelation(StrEnum):
    EQUIVALENT_TOPIC = "equivalent_topic"
    PARTIAL_OVERLAP = "partial_overlap"
    RELATED_TOPIC = "related_topic"
    DOC_SPECIFIC = "doc_specific"
    NO_MATCH = "no_match"
    NEEDS_REVIEW = "needs_review"


class AlignmentUnit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    unit_id: str
    doc_id: str
    scope: Scope
    granularity: Literal["section"] = "section"
    heading_label: str | None = None
    heading: str | None = None
    node_ids: list[str]
    source_hashes: list[str]
    source_urls: list[str]
    text_excerpt: str
    hash: str


class AlignmentMember(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    unit_ids: list[str]
    node_ids: list[str]
    source_hashes: list[str]


class AlignmentQuote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    node_id: str
    quote: str


class PairwiseAlignment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alignment_id: str
    pair_key: str
    topic_label: str
    relation: ProgressiveRelation
    members: list[AlignmentMember]
    source_quotes: list[AlignmentQuote] = Field(default_factory=list)
    rationale: str
    confidence: float = Field(ge=0.0, le=1.0)
    needs_human_review: bool = False
    method: str
    hash: str


class PairwiseAlignmentIndex(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pair_key: str
    doc_a: str
    doc_b: str
    stage_version: str
    units_file_a: str
    units_file_b: str
    alignment_records: int
    relation_counts: dict[str, int]
    unmatched_a: int
    unmatched_b: int
    coverage_a: float
    coverage_b: float
    generated_at: str


class CoverageReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pair_key: str
    doc_a: str
    doc_b: str
    total_nodes_a: int
    total_nodes_b: int
    covered_nodes_a: int
    covered_nodes_b: int
    unmatched_nodes_a: list[str]
    unmatched_nodes_b: list[str]
    coverage_a: float
    coverage_b: float
    valid: bool
    errors: list[str] = Field(default_factory=list)


# DictionaryTerm model removed in sprint 2026-05-24-llm-dictionary-extraction.
# Phase 2 introduces triage candidates below; Phase 3 reintroduces a new
# DictionaryTerm produced by the LLM-extraction agent (Stage B).


class TermCategory(StrEnum):
    METRIC = "metric"
    METHODOLOGY = "methodology"
    LEGAL_ENTITY = "legal_entity"
    RISK_FACTOR = "risk_factor"
    RISK_CLASS = "risk_class"
    INSTRUMENT = "instrument"
    REGULATORY_CONSTRUCT = "regulatory_construct"


class ReviewStatus(StrEnum):
    AUTO = "auto"
    NEEDS_REVIEW = "needs_review"


class SourceQuote(BaseModel):
    """A verbatim citation from a Stage A candidate's evidence."""

    model_config = ConfigDict(extra="forbid")

    doc: str
    node_id: str
    quote: str  # must appear verbatim in some Stage A evidence row


class DictionaryTerm(BaseModel):
    """Output of Stage B (agent-driven LLM extraction).

    Produced per-doc into data/dictionary/<DOC>/terms.jsonl. A cross-doc
    merged view is built in Phase 4 (data/dictionary/cross_doc/terms.jsonl).
    """

    model_config = ConfigDict(extra="forbid")

    term_id: str  # stable id; sha256 of canonical_term + category, first 16 hex chars
    canonical_term: str
    aliases: list[str] = Field(default_factory=list)
    definition: str
    category: TermCategory
    docs: list[str]  # docs this term is sourced from
    source_candidate_ids: list[str]  # Stage A candidate ids that contributed
    source_quotes: list[SourceQuote]  # at least one verbatim citation required
    confidence: float = Field(ge=0.0, le=1.0)
    review_status: ReviewStatus = ReviewStatus.AUTO
    stage_version: Literal["dictionary.llm.v1"] = "dictionary.llm.v1"
    hash: str


class RejectedCandidate(BaseModel):
    """A Stage A candidate the agent explicitly chose not to promote.

    rejected.jsonl + DictionaryTerm.source_candidate_ids must together cover
    every candidate_id in candidates.jsonl (no silent drops).
    """

    model_config = ConfigDict(extra="forbid")

    candidate_id: str
    surface: str
    reason: str  # e.g. "not_a_term", "credit_rating", "ambiguous", "duplicate_of:<term_id>"
    stage_version: Literal["dictionary.llm.v1"] = "dictionary.llm.v1"


class TermsRun(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    started_at: str
    finished_at: str
    candidates_processed: int
    terms_added: int
    terms_merged: int
    rejected: int
    agent: str
    model: str | None = None


class TermsIndex(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    terms_total: int
    by_category: dict[str, int]
    by_review_status: dict[str, int]
    source_hashes: dict[str, str]  # of candidates.jsonl etc.
    stage_version: Literal["dictionary.llm.v1"] = "dictionary.llm.v1"
    generated_at: str
    runs: list[TermsRun] = Field(default_factory=list)


class CandidateType(StrEnum):
    ACRONYM = "acronym"
    DEFINED_TERM = "defined_term"
    KEYWORD = "keyword"
    NOUN_PHRASE = "noun_phrase"


class CandidateEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc: str
    node_id: str
    context_before: str
    context_match: str
    context_after: str


class Candidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str
    surface: str
    candidate_type: CandidateType
    proposed_expansion: str | None = None
    docs: list[str]
    occurrence_count: int
    evidence: list[CandidateEvidence]
    evidence_truncated: bool = False
    stage_version: Literal["dictionary.triage.v1"] = "dictionary.triage.v1"
    hash: str


class DroppedCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    candidate_id: str
    surface: str
    candidate_type: CandidateType
    docs: list[str]
    occurrence_count: int
    reason: str
    stage_version: Literal["dictionary.triage.v1"] = "dictionary.triage.v1"


class CandidatesIndex(BaseModel):
    model_config = ConfigDict(extra="forbid")

    doc_id: str
    kept_counts: dict[str, int]
    dropped_counts: dict[str, int]
    source_hashes: dict[str, str]
    stage_version: Literal["dictionary.triage.v1"] = "dictionary.triage.v1"
    generated_at: str


def export_json_schema(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    schema_json = json.dumps(Node.model_json_schema(), ensure_ascii=False, indent=2, sort_keys=True)
    path.write_text(schema_json + "\n", encoding="utf-8")
