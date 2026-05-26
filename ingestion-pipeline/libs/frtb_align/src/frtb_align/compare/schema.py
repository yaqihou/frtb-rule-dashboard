from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

STAGE_VERSION = "compare.eu_us2026.v1"


class AnchorRef(BaseModel):
    """Stable reference back to a parsed node, with the deep-link the report renders."""

    model_config = ConfigDict(extra="forbid")

    node_id: str
    heading_label: str | None = None
    url: str
    source_hash: str  # must equal the parsed node's ``hash`` at write time


class AbsenceEvidence(BaseModel):
    """Evidence supporting an absence claim (e.g. "EU has X, US 2026 does not").

    The bundler records Layer A retrieval signals for the other side so
    the validator can audit why the agent concluded a concept is absent.
    """

    model_config = ConfigDict(extra="forbid")

    side: Literal["eu", "us2026"]  # the side the concept is *absent* from
    search_terms: list[str] = Field(default_factory=list)
    max_alignment_score: float
    threshold: float


class Provenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    alignment_ids: list[str] = Field(default_factory=list)  # hashes from align stage
    context_bundle_hash: str | None = None  # hash of the bundle the writer consumed
    absence_evidence: list[AbsenceEvidence] = Field(default_factory=list)


class ComparisonCard(BaseModel):
    """A single topic-cluster comparison card.

    Every sentence in ``summary_eu`` / ``summary_us2026`` / ``differences`` MUST
    be grounded in one of the declared anchors of the relevant side; the
    validator (``frtb_align.validate``) enforces this on write.
    """

    model_config = ConfigDict(extra="forbid")

    card_id: str
    cluster: str  # cluster_id from taxonomy registry
    topic: str  # human-readable cluster name
    eu_anchors: list[AnchorRef] = Field(default_factory=list)
    us2026_anchors: list[AnchorRef] = Field(default_factory=list)
    summary_eu: str
    summary_us2026: str
    differences: str
    open_questions: list[str] = Field(default_factory=list)
    provenance: Provenance
    method: Literal["compare.eu_us2026.v1"] = "compare.eu_us2026.v1"
    hash: str


class SectionPair(BaseModel):
    """A single row of the appendix section-pairing table (Layer A surface, no LLM).

    Mechanically derived from ``data/alignments/EU_vs_US_NPR_2026.jsonl``; the
    writer agent does not author these.
    """

    model_config = ConfigDict(extra="forbid")

    eu_node_id: str
    eu_heading_label: str | None
    eu_url: str
    us2026_node_id: str
    us2026_heading_label: str | None
    us2026_url: str
    relation: str  # AlignmentRelation value
    score: float
    rank: int
    alignment_hash: str
