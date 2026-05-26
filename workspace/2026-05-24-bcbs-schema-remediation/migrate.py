"""One-shot migration: rename divergent fields in 108 MAR32/MAR33 records to the locked
agent-record schema.

Locked schema (per .opencode/skills/frtb-ingestion-pipeline/SKILL.md):
    doc_id, scope, node_id, source_stage, agent_stage,
    text_summary, keywords,
    obligations[{actor,modal,text}], definitions[{term,definition}],
    cross_references, confidence, needs_human_review, reason

Divergent records (lines 325-432) carry:
    node_id, summary, key_terms, definitions, cross_references, obligations,
    notes, flags, enriched_at, enrichment_method

Mapping:
    summary           -> text_summary
    key_terms         -> keywords
    notes             -> reason
    flags (list[str]) -> needs_human_review = len(flags) > 0; flag values prepended to reason
    enrichment_method -> dropped (agent_stage set explicitly)
    enriched_at       -> dropped
    (add)             -> doc_id="BCBS", scope="market-risk",
                          source_stage="enrich.lexical.v1",
                          agent_stage="enrich.agent.v1",
                          confidence=0.85 (default; not captured by drifted session)

Run: uv run python workspace/2026-05-24-bcbs-schema-remediation/migrate.py
"""
from __future__ import annotations

import json
from pathlib import Path

SRC = Path("data/enriched/BCBS/semantic_enrichment.jsonl")
LOCKED_FIELDS = {
    "doc_id", "scope", "node_id", "source_stage", "agent_stage",
    "text_summary", "keywords", "obligations", "definitions",
    "cross_references", "confidence", "needs_human_review", "reason",
}
DIVERGENT_MARKER = "summary"  # field present only on divergent records

DEFAULTS = {
    "doc_id": "BCBS",
    "scope": "market-risk",
    "source_stage": "enrich.lexical.v1",
    "agent_stage": "enrich.agent.v1",
    "confidence": 0.85,
}


def migrate_record(r: dict) -> dict:
    if DIVERGENT_MARKER not in r:
        return r  # already locked-schema; pass through unchanged
    flags = r.pop("flags", [])
    notes = r.pop("notes", "")
    needs_review = len(flags) > 0
    reason_parts = []
    if flags:
        reason_parts.append("flags=" + ",".join(flags))
    if notes.strip():
        reason_parts.append(notes.strip())
    new = {
        "doc_id": DEFAULTS["doc_id"],
        "scope": DEFAULTS["scope"],
        "node_id": r["node_id"],
        "source_stage": DEFAULTS["source_stage"],
        "agent_stage": DEFAULTS["agent_stage"],
        "text_summary": r.pop("summary"),
        "keywords": r.pop("key_terms", []),
        "obligations": r.get("obligations", []),
        "definitions": r.get("definitions", []),
        "cross_references": r.get("cross_references", []),
        "confidence": DEFAULTS["confidence"],
        "needs_human_review": needs_review,
        "reason": "; ".join(reason_parts),
    }
    # drop enriched_at and enrichment_method implicitly (not copied)
    return new


def main() -> None:
    records = [json.loads(l) for l in SRC.read_text().splitlines() if l.strip()]
    migrated_count = 0
    out_lines = []
    for r in records:
        if DIVERGENT_MARKER in r:
            r2 = migrate_record(r)
            migrated_count += 1
        else:
            r2 = r
        # enforce field set
        extra = set(r2.keys()) - LOCKED_FIELDS
        missing = LOCKED_FIELDS - set(r2.keys())
        if extra or missing:
            raise SystemExit(
                f"node {r2.get('node_id')}: extra={extra} missing={missing}"
            )
        out_lines.append(json.dumps(r2, ensure_ascii=False))
    SRC.write_text("\n".join(out_lines) + "\n")
    print(f"Total records: {len(records)}")
    print(f"Migrated: {migrated_count}")
    print(f"Unchanged: {len(records) - migrated_count}")


if __name__ == "__main__":
    main()
