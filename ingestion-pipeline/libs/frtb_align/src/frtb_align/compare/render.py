"""Phase 5 — comparison report renderer.

Reads validated comparison cards (``reports/<r>/cards.jsonl``) and emits:

- ``market_risk_comparison.md`` — topic-cluster cards grouped by registry order,
  each card showing summaries, differences, open questions, and inline anchor
  links back to the parsed sources.
- ``market_risk_comparison.html`` — same content via a Jinja2 template (no
  Markdown→HTML conversion to avoid pulling in a new dependency; the HTML is
  rendered directly from the structured cards).
- ``appendix_section_pairs.md`` — section-by-section pairing table derived
  mechanically from ``data/alignments/EU_vs_US_NPR_2026.jsonl`` (top-1 per
  anchor). The writer agent does not author this; it is Layer A surface.

The renderer is deterministic and pure-Python. It does not load any LLM or
embed agent code; it consumes already-validated cards.

See:
- ``workspace/2026-05-25-eu-vs-us2026-comparison/IP01-eu-vs-us2026-comparison.md`` § Phase 5
- ``workspace/2026-05-25-eu-vs-us2026-comparison/DR01-comparison-and-validation-design.md``
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from jinja2 import Template
from pydantic import ValidationError

from frtb_align.compare.schema import ComparisonCard, SectionPair
from frtb_align.compare.taxonomy import CLUSTERS

DEFAULT_REPORTS_DIR = Path("reports")
DEFAULT_ALIGN_DIR = Path("data/alignments")
DEFAULT_PARSED_DIR = Path("data/parsed")
DEFAULT_REPORT_NAME = "eu_vs_us2026"

ALIGNMENT_FILE_EU_TO_US = "EU_vs_US_NPR_2026.jsonl"


# --------------------------------------------------------------------------- #
# Parsed-node lookup for appendix URL resolution                              #
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class _NodeMeta:
    heading_label: str | None
    url: str


def _load_node_index(jsonl_path: Path) -> dict[str, _NodeMeta]:
    """Return ``node_id -> (heading_label, url)`` from a parsed JSONL."""
    out: dict[str, _NodeMeta] = {}
    if not jsonl_path.exists():
        return out
    with jsonl_path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            src = row.get("source") or {}
            out[row["node_id"]] = _NodeMeta(
                heading_label=row.get("heading_label"),
                url=src.get("url", ""),
            )
    return out


# --------------------------------------------------------------------------- #
# Card loading                                                                 #
# --------------------------------------------------------------------------- #


def load_cards(cards_path: Path) -> list[ComparisonCard]:
    """Strict-load validated cards. Raises ``ValidationError`` on malformed rows."""
    cards: list[ComparisonCard] = []
    with cards_path.open(encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                cards.append(ComparisonCard.model_validate_json(line))
            except ValidationError as exc:  # pragma: no cover - re-raised
                raise ValidationError.from_exception_data(
                    title=f"{cards_path}:{line_no}",
                    line_errors=exc.errors(),  # type: ignore[arg-type]
                ) from exc
    return cards


def group_by_cluster(cards: Iterable[ComparisonCard]) -> dict[str, list[ComparisonCard]]:
    """Return ``cluster_id -> cards`` preserving stable order within each bucket."""
    buckets: dict[str, list[ComparisonCard]] = {c.cluster_id: [] for c in CLUSTERS}
    for card in cards:
        buckets.setdefault(card.cluster, []).append(card)
    # Stable secondary sort by card_id so re-runs are byte-identical.
    for cid in buckets:
        buckets[cid].sort(key=lambda c: c.card_id)
    return buckets


# --------------------------------------------------------------------------- #
# Markdown renderer                                                            #
# --------------------------------------------------------------------------- #


def _format_anchor_md(label: str, heading: str | None, url: str) -> str:
    text = f"{label}: {heading}" if heading else label
    return f"[{text}]({url})" if url else text


def render_markdown(cards: Iterable[ComparisonCard]) -> str:
    """Render cards to a single Markdown document grouped by cluster."""
    buckets = group_by_cluster(cards)
    lines: list[str] = []
    lines.append("# EU vs US NPR 2026 — Market Risk Comparison")
    lines.append("")
    lines.append(
        "Generated from validated comparison cards. Each claim sentence is "
        "grounded in the declared anchors of its side (sentence-recall ≥ 0.7); "
        "see `workspace/2026-05-25-eu-vs-us2026-comparison/DR01`."
    )
    lines.append("")
    cluster_lookup = {c.cluster_id: c for c in CLUSTERS}
    for cluster_id, bucket in buckets.items():
        if not bucket:
            continue
        cluster = cluster_lookup.get(cluster_id)
        title = cluster.name if cluster else cluster_id
        lines.append(f"## {title}")
        bcbs = cluster.bcbs_anchor if cluster else None
        if bcbs:
            lines.append(f"_BCBS anchor: {bcbs}_")
            lines.append("")
        for card in bucket:
            lines.append(f"### {card.topic} — `{card.card_id}`")
            lines.append("")
            lines.append("**EU.**")
            lines.append("")
            lines.append(card.summary_eu.strip())
            lines.append("")
            if card.eu_anchors:
                lines.append("EU anchors:")
                for ref in card.eu_anchors:
                    lines.append(
                        f"- {_format_anchor_md(ref.node_id, ref.heading_label, ref.url)}"
                    )
                lines.append("")
            lines.append("**US NPR 2026.**")
            lines.append("")
            lines.append(card.summary_us2026.strip())
            lines.append("")
            if card.us2026_anchors:
                lines.append("US NPR 2026 anchors:")
                for ref in card.us2026_anchors:
                    lines.append(
                        f"- {_format_anchor_md(ref.node_id, ref.heading_label, ref.url)}"
                    )
                lines.append("")
            lines.append("**Differences.**")
            lines.append("")
            lines.append(card.differences.strip())
            lines.append("")
            if card.open_questions:
                lines.append("**Open questions.**")
                lines.append("")
                for q in card.open_questions:
                    lines.append(f"- {q}")
                lines.append("")
            absence = card.provenance.absence_evidence
            if absence:
                lines.append("**Absence evidence.**")
                lines.append("")
                for ev in absence:
                    terms = ", ".join(ev.search_terms) or "(none)"
                    lines.append(
                        f"- side=`{ev.side}` max_alignment_score="
                        f"{ev.max_alignment_score:.3f} threshold={ev.threshold:.3f} "
                        f"search_terms=[{terms}]"
                    )
                lines.append("")
    return "\n".join(lines).rstrip() + "\n"


# --------------------------------------------------------------------------- #
# HTML renderer (no Markdown→HTML conversion; templated directly)              #
# --------------------------------------------------------------------------- #


_HTML_TEMPLATE = Template(
    """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>EU vs US NPR 2026 — Market Risk Comparison</title>
<style>
body{font-family:system-ui,sans-serif;margin:2rem;line-height:1.5;max-width:60rem}
h1{border-bottom:2px solid #444;padding-bottom:.3rem}
h2{margin-top:2rem;border-bottom:1px solid #ccc;padding-bottom:.2rem}
h3{margin-top:1.5rem}
.bcbs{color:#666;font-style:italic;margin-top:-.5rem}
.anchors{margin:.3rem 0 .8rem 0;padding-left:1.2rem;font-size:.92rem}
.label{font-weight:600;margin-top:.8rem}
p.body{white-space:pre-wrap}
.absence{font-family:ui-monospace,Menlo,monospace;font-size:.85rem;color:#444}
code{background:#f4f4f4;padding:0 .25rem;border-radius:3px}
</style>
</head>
<body>
<h1>EU vs US NPR 2026 — Market Risk Comparison</h1>
<p>Generated from validated comparison cards. Each claim sentence is grounded
in the declared anchors of its side (sentence-recall &ge; 0.7);
see <code>DR01</code>.</p>
{% for group in groups %}
  <h2>{{ group.title }}</h2>
  {% if group.bcbs %}<p class="bcbs">BCBS anchor: {{ group.bcbs }}</p>{% endif %}
  {% for card in group.cards %}
    <h3>{{ card.topic }} <code>{{ card.card_id }}</code></h3>

    <p class="label">EU.</p>
    <p class="body">{{ card.summary_eu }}</p>
    {% if card.eu_anchors %}
    <ul class="anchors">
      {% for ref in card.eu_anchors %}
        <li>
          {% if ref.url %}<a href="{{ ref.url }}">{% endif %}{{ ref.node_id
          }}{% if ref.heading_label %}: {{ ref.heading_label
          }}{% endif %}{% if ref.url %}</a>{% endif %}
        </li>
      {% endfor %}
    </ul>
    {% endif %}

    <p class="label">US NPR 2026.</p>
    <p class="body">{{ card.summary_us2026 }}</p>
    {% if card.us2026_anchors %}
    <ul class="anchors">
      {% for ref in card.us2026_anchors %}
        <li>
          {% if ref.url %}<a href="{{ ref.url }}">{% endif %}{{ ref.node_id
          }}{% if ref.heading_label %}: {{ ref.heading_label
          }}{% endif %}{% if ref.url %}</a>{% endif %}
        </li>
      {% endfor %}
    </ul>
    {% endif %}

    <p class="label">Differences.</p>
    <p class="body">{{ card.differences }}</p>

    {% if card.open_questions %}
    <p class="label">Open questions.</p>
    <ul>{% for q in card.open_questions %}<li>{{ q }}</li>{% endfor %}</ul>
    {% endif %}

    {% if card.absence %}
    <p class="label">Absence evidence.</p>
    <ul class="absence">
      {% for ev in card.absence %}
        <li>side=<code>{{ ev.side }}</code>
            max_alignment_score={{ "%.3f"|format(ev.max_alignment_score) }}
            threshold={{ "%.3f"|format(ev.threshold) }}
            search_terms=[{{ ev.search_terms|join(", ") }}]</li>
      {% endfor %}
    </ul>
    {% endif %}
  {% endfor %}
{% endfor %}
</body>
</html>
"""
)


def render_html(cards: Iterable[ComparisonCard]) -> str:
    """Render cards to a self-contained HTML document."""
    buckets = group_by_cluster(cards)
    cluster_lookup = {c.cluster_id: c for c in CLUSTERS}
    groups = []
    for cluster_id, bucket in buckets.items():
        if not bucket:
            continue
        cluster = cluster_lookup.get(cluster_id)
        groups.append(
            {
                "title": cluster.name if cluster else cluster_id,
                "bcbs": cluster.bcbs_anchor if cluster else None,
                "cards": [
                    {
                        "card_id": c.card_id,
                        "topic": c.topic,
                        "summary_eu": c.summary_eu,
                        "summary_us2026": c.summary_us2026,
                        "differences": c.differences,
                        "open_questions": c.open_questions,
                        "eu_anchors": c.eu_anchors,
                        "us2026_anchors": c.us2026_anchors,
                        "absence": c.provenance.absence_evidence,
                    }
                    for c in bucket
                ],
            }
        )
    return _HTML_TEMPLATE.render(groups=groups)


# --------------------------------------------------------------------------- #
# Appendix: section-by-section pairings from Layer A                           #
# --------------------------------------------------------------------------- #


def build_section_pairs(
    alignment_path: Path,
    eu_index: dict[str, _NodeMeta],
    us_index: dict[str, _NodeMeta],
    *,
    top_k: int = 1,
) -> list[SectionPair]:
    """Project the alignment JSONL into appendix-row tuples.

    Keeps only ``rank <= top_k`` per anchor and skips rows whose anchor or
    candidate is missing from the parsed indexes (so the appendix never
    surfaces a broken link).
    """
    pairs: list[SectionPair] = []
    with alignment_path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if int(row.get("rank", 0)) > top_k:
                continue
            anchor = row["anchor_node_id"]
            cand = row["candidate_node_id"]
            eu = eu_index.get(anchor)
            us = us_index.get(cand)
            if eu is None or us is None:
                continue
            pairs.append(
                SectionPair(
                    eu_node_id=anchor,
                    eu_heading_label=eu.heading_label,
                    eu_url=eu.url,
                    us2026_node_id=cand,
                    us2026_heading_label=us.heading_label,
                    us2026_url=us.url,
                    relation=row["relation"],
                    score=float(row["score"]),
                    rank=int(row["rank"]),
                    alignment_hash=row["hash"],
                )
            )
    pairs.sort(key=lambda p: (p.eu_node_id, p.rank))
    return pairs


def render_appendix(pairs: Iterable[SectionPair]) -> str:
    """Render the section-pairing table as Markdown."""
    lines: list[str] = []
    lines.append("# Appendix — EU ↔ US NPR 2026 Section Pairings")
    lines.append("")
    lines.append(
        "Mechanically derived from `data/alignments/EU_vs_US_NPR_2026.jsonl` "
        "(BM25, top-1 per EU anchor). Lexical only — treat as a navigation aid, "
        "not a legal equivalence claim."
    )
    lines.append("")
    lines.append("| EU | US NPR 2026 | Relation | Score |")
    lines.append("| --- | --- | --- | --- |")
    for p in pairs:
        eu_cell = _format_anchor_md(p.eu_node_id, p.eu_heading_label, p.eu_url)
        us_cell = _format_anchor_md(p.us2026_node_id, p.us2026_heading_label, p.us2026_url)
        lines.append(f"| {eu_cell} | {us_cell} | {p.relation} | {p.score:.2f} |")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- #
# Orchestration                                                                #
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class RenderResult:
    markdown_path: Path
    html_path: Path
    appendix_path: Path
    card_count: int
    pair_count: int


def render_report(
    report_name: str = DEFAULT_REPORT_NAME,
    *,
    reports_dir: Path = DEFAULT_REPORTS_DIR,
    parsed_dir: Path = DEFAULT_PARSED_DIR,
    align_dir: Path = DEFAULT_ALIGN_DIR,
) -> RenderResult:
    """End-to-end: load validated cards + alignment, write the three artifacts."""
    report_dir = reports_dir / report_name
    cards_path = report_dir / "cards.jsonl"
    if not cards_path.exists():
        raise FileNotFoundError(
            f"no validated cards at {cards_path}; "
            "run the comparison driver and the writer agent first"
        )
    cards = load_cards(cards_path)
    md_path = report_dir / "market_risk_comparison.md"
    html_path = report_dir / "market_risk_comparison.html"
    md_path.write_text(render_markdown(cards), encoding="utf-8")
    html_path.write_text(render_html(cards), encoding="utf-8")

    alignment_path = align_dir / ALIGNMENT_FILE_EU_TO_US
    if not alignment_path.exists():
        raise FileNotFoundError(
            f"missing alignment file {alignment_path}; run `make align-eu-us2026`"
        )
    eu_index = _load_node_index(parsed_dir / "EU" / "market-risk.jsonl")
    us_index = _load_node_index(parsed_dir / "US_NPR_2026" / "market-risk.jsonl")
    pairs = build_section_pairs(alignment_path, eu_index, us_index, top_k=1)
    appendix_path = report_dir / "appendix_section_pairs.md"
    appendix_path.write_text(render_appendix(pairs), encoding="utf-8")

    return RenderResult(
        markdown_path=md_path,
        html_path=html_path,
        appendix_path=appendix_path,
        card_count=len(cards),
        pair_count=len(pairs),
    )


# Re-exported here so the CLI/tests don't import a private helper.
load_node_index = _load_node_index


__all__ = [
    "RenderResult",
    "build_section_pairs",
    "group_by_cluster",
    "load_cards",
    "load_node_index",
    "render_appendix",
    "render_html",
    "render_markdown",
    "render_report",
]
