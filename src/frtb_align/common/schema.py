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
    prompt_version: str
    model_id: str
    cache_key: str
    hash: str


class AlignmentRelation(StrEnum):
    EQUIVALENT = "equivalent"
    RELATED = "related"
    PARTIAL = "partial"
    NO_MATCH = "no_match"


class AlignmentRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    anchor_doc_id: str
    anchor_node_id: str
    candidate_doc_id: str
    candidate_node_id: str
    rank: int
    score: float
    relation: AlignmentRelation
    method: str
    explanation: str
    source_hashes: dict[str, str]
    hash: str


class DictionaryTerm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    term_id: str
    term: str
    normalized_term: str
    docs: list[str]
    node_ids: list[str]
    definitions: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    occurrence_count: int
    hash: str


def export_json_schema(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    schema_json = json.dumps(Node.model_json_schema(), ensure_ascii=False, indent=2, sort_keys=True)
    path.write_text(schema_json + "\n", encoding="utf-8")
