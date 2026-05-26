"""Validation report types."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ViolationCode = Literal[
    "stale_anchor",
    "unverified_quote",
    "unsupported_claim",
    "missing_absence_evidence",
]


class Violation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    card_id: str
    cluster: str
    code: ViolationCode
    side: Literal["eu", "us2026", "both", "n/a"] = "n/a"
    location: str  # e.g. "eu_anchors[2]", "summary_eu", "differences", "quote"
    detail: str
    snippet: str | None = None
    score: float | None = None  # e.g. Jaccard score when applicable


class ValidationReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report: str  # e.g. "eu_vs_us2026"
    method: str = "validate.eu_us2026.v1"
    cards_total: int
    cards_valid: int
    cards_failed: int
    violations: list[Violation] = Field(default_factory=list)
