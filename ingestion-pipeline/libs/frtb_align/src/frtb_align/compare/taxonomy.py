"""Cluster taxonomy registry for the EU vs US NPR 2026 comparison report.

The spine is taken from BCBS MAR section groupings so the report's structure
stays stable regardless of EU/US article renumbering. Two ``misc-*-only``
buckets absorb content with no counterpart on the other side.

Seeds are best-effort hints; the context bundler expands them via the Layer A
alignment graph, so missing a seed degrades evidence quality but does not
break the bundle.
"""

from __future__ import annotations

from typing import Final

from pydantic import BaseModel, ConfigDict, Field


class Cluster(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cluster_id: str
    name: str
    bcbs_anchor: str | None = None  # e.g. "MAR21" — informational
    keywords: list[str] = Field(default_factory=list)
    eu_seed_articles: list[str] = Field(default_factory=list)  # heading_label values
    us2026_seed_sections: list[str] = Field(default_factory=list)  # heading_label values
    notes: str = ""


CLUSTERS: Final[list[Cluster]] = [
    Cluster(
        cluster_id="scope-and-approaches",
        name="Scope and approaches",
        bcbs_anchor="MAR10/MAR20",
        keywords=["approach", "scope", "trading book", "own funds requirement", "market risk"],
        eu_seed_articles=["Article 325", "Article 325a", "Article 325b", "Article 325c"],
        us2026_seed_sections=["§__.201", "§__.203", "§__.204"],
        notes="Overall approach taxonomy (ASA/AIMA/SSA in EU; standardised / models-based in US).",
    ),
    Cluster(
        cluster_id="trading-banking-boundary",
        name="Trading book / banking book boundary",
        bcbs_anchor="MAR11/MAR12",
        keywords=[
            "trading book", "non-trading book", "boundary",
            "reclassification", "covered position",
        ],
        eu_seed_articles=["Article 325", "Article 325a"],
        us2026_seed_sections=["§__.204", "§__.205"],
        notes="Definition and scope of positions subject to market-risk capital.",
    ),
    Cluster(
        cluster_id="ima-approval-desk-structure",
        name="IMA approval and trading-desk structure",
        bcbs_anchor="MAR30/MAR31",
        keywords=[
            "permission", "trading desk", "internal model",
            "approval", "alternative internal model",
        ],
        eu_seed_articles=[
            "Article 325az", "Article 325ba", "Article 325bh",
            "Article 325bi", "Article 325bj",
        ],
        us2026_seed_sections=["§__.212", "§__.214"],
        notes="Conditions and supervisory permission to use internal models for FRTB.",
    ),
    Cluster(
        cluster_id="pla-test",
        name="P&L attribution test",
        bcbs_anchor="MAR32",
        keywords=["profit and loss attribution", "PLA", "hypothetical", "risk-theoretical"],
        eu_seed_articles=["Article 325bg"],
        us2026_seed_sections=["§__.213"],
        notes="PLA traffic-light test and desk eligibility consequences.",
    ),
    Cluster(
        cluster_id="backtesting",
        name="Backtesting",
        bcbs_anchor="MAR32",
        keywords=["back-testing", "backtesting", "exception", "multiplication factor", "VaR"],
        eu_seed_articles=["Article 325bf"],
        us2026_seed_sections=["§__.213"],
        notes="Regulatory backtesting requirements and multipliers.",
    ),
    Cluster(
        cluster_id="nmrf",
        name="Non-modellable risk factors (NMRF)",
        bcbs_anchor="MAR33",
        keywords=["non-modellable", "modellability", "stress scenario", "NMRF"],
        eu_seed_articles=["Article 325be", "Article 325bk"],
        us2026_seed_sections=["§__.214", "§__.215"],
        notes="Modellability assessment and stress scenario risk measure.",
    ),
    Cluster(
        cluster_id="sbm-delta",
        name="SBM — Delta",
        bcbs_anchor="MAR21",
        keywords=["delta", "sensitivity", "risk weight", "bucket", "correlation"],
        eu_seed_articles=[
            "Article 325e", "Article 325f", "Article 325h",
            "Article 325r", "Article 325t",
            "Article 325ae", "Article 325af", "Article 325ag",
            "Article 325ah", "Article 325ap", "Article 325as", "Article 325av",
        ],
        us2026_seed_sections=["§__.206", "§__.207", "§__.208", "§__.209"],
        notes="Delta sensitivities-based method across GIRR, CSR, equity, commodity, FX.",
    ),
    Cluster(
        cluster_id="sbm-vega",
        name="SBM — Vega",
        bcbs_anchor="MAR21",
        keywords=["vega", "implied volatility", "option"],
        eu_seed_articles=["Article 325f", "Article 325s", "Article 325ax", "Article 325ay"],
        us2026_seed_sections=["§__.207", "§__.209"],
        notes="Vega risk treatment under SBM.",
    ),
    Cluster(
        cluster_id="sbm-curvature",
        name="SBM — Curvature",
        bcbs_anchor="MAR21",
        keywords=["curvature", "shock", "convexity", "option"],
        eu_seed_articles=["Article 325g", "Article 325ax", "Article 325ay"],
        us2026_seed_sections=["§__.207", "§__.209"],
        notes="Curvature risk treatment under SBM.",
    ),
    Cluster(
        cluster_id="drc-non-securitisation",
        name="DRC — non-securitisation",
        bcbs_anchor="MAR22",
        keywords=["default risk", "jump-to-default", "JTD", "non-securitisation"],
        eu_seed_articles=[
            "Article 325v", "Article 325w", "Article 325x", "Article 325y", "Article 325z",
        ],
        us2026_seed_sections=["§__.210"],
        notes="Default risk charge for non-securitisation positions.",
    ),
    Cluster(
        cluster_id="drc-securitisation-non-ctp",
        name="DRC — securitisation (non-CTP)",
        bcbs_anchor="MAR22",
        keywords=["securitisation", "default risk", "non-CTP", "non-correlation trading"],
        eu_seed_articles=["Article 325aa", "Article 325ab"],
        us2026_seed_sections=["§__.210"],
        notes=(
            "Default risk charge for securitisation positions outside the "
            "correlation trading portfolio."
        ),
    ),
    Cluster(
        cluster_id="drc-securitisation-ctp",
        name="DRC — securitisation (CTP / ACTP)",
        bcbs_anchor="MAR22",
        keywords=["correlation trading", "ACTP", "CTP", "securitisation"],
        eu_seed_articles=["Article 325ac", "Article 325ad", "Article 325ak", "Article 325al"],
        us2026_seed_sections=["§__.210"],
        notes="Default risk charge for the correlation trading portfolio.",
    ),
    Cluster(
        cluster_id="rrao",
        name="Residual Risk Add-On (RRAO)",
        bcbs_anchor="MAR23",
        keywords=["residual risk", "exotic", "add-on", "RRAO"],
        eu_seed_articles=["Article 325u"],
        us2026_seed_sections=["§__.211"],
        notes="Residual risk add-on for exotic and other residual risks.",
    ),
    Cluster(
        cluster_id="disclosures",
        name="Disclosures and reporting",
        bcbs_anchor=None,
        keywords=["disclosure", "reporting", "document"],
        eu_seed_articles=[],
        us2026_seed_sections=["§__.217"],
        notes="Public disclosure and supervisory reporting obligations.",
    ),
    Cluster(
        cluster_id="simplified-sa",
        name="Simplified standardised approach",
        bcbs_anchor="MAR40",
        keywords=["simplified standardised", "position risk", "FX risk", "commodity risk"],
        eu_seed_articles=["Article 325a", "Article 326", "Article 335", "Article 351"],
        us2026_seed_sections=[],
        notes="EU retains a simplified standardised approach (CRR Chapter 2-4); US 2026 does not.",
    ),
    Cluster(
        cluster_id="misc-eu-only",
        name="Misc — EU-only content",
        bcbs_anchor=None,
        keywords=[],
        eu_seed_articles=["Article 325b", "Article 325ba"],
        us2026_seed_sections=[],
        notes="Catch-all for EU content with no clear US counterpart.",
    ),
    Cluster(
        cluster_id="misc-us2026-only",
        name="Misc — US 2026-only content",
        bcbs_anchor=None,
        keywords=[],
        eu_seed_articles=[],
        us2026_seed_sections=["§__.201", "§__.216"],
        notes=(
            "Catch-all for US content with no clear EU counterpart "
            "(reservations of authority, reserved)."
        ),
    ),
]

CLUSTERS_BY_ID: Final[dict[str, Cluster]] = {c.cluster_id: c for c in CLUSTERS}


def get_cluster(cluster_id: str) -> Cluster:
    if cluster_id not in CLUSTERS_BY_ID:
        raise KeyError(
            f"unknown cluster_id={cluster_id!r}; "
            f"known={sorted(CLUSTERS_BY_ID)}"
        )
    return CLUSTERS_BY_ID[cluster_id]
