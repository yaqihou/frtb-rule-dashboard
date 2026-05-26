# IR01 — BCBS semantic_enrichment schema remediation

## Context

During BCBS market-risk semantic enrichment (sprint `2026-05-23-opencode-orchestrator`, session 10 of 11), the orchestrator agent silently wrote 108 records using a divergent field schema for nodes `MAR32#introduction` through `MAR33.46` (parsed-file lines 325–432). The drift was detected by the agent itself during session 11 pre-flight, before any further writes.

The locked agent-record schema (per `.opencode/skills/frtb-ingestion-pipeline/SKILL.md` "Per-node output shape" section):

```
doc_id, scope, node_id, source_stage, agent_stage,
text_summary, keywords,
obligations[{actor,modal,text}], definitions[{term,definition}],
cross_references, confidence, needs_human_review, reason
```

Divergent records carried instead:

```
node_id, summary, key_terms, definitions, cross_references, obligations,
notes, flags, enriched_at, enrichment_method
```

Missing entirely: `doc_id`, `scope`, `source_stage`, `agent_stage`, `confidence`.

## Decision (made in-conversation, no DR)

User chose **Path 1**: complete BCBS market-risk MAR99 in the locked schema first (done in session 11 — 25 records, schema-clean), then perform isolated mechanical schema remediation on the 108 divergent records as a separate reversible change. Defer all other follow-ups (MAR21.8 vega/curvature re-read, MAR32/MAR33 truncation re-reads, MAR99 table extractor, MAR99.22 enumeration) to subsequent passes.

## Action

Wrote `workspace/2026-05-24-bcbs-schema-remediation/migrate.py` — a one-shot script that:

1. Reads `data/enriched/BCBS/semantic_enrichment.jsonl` (457 records).
2. Identifies divergent records by presence of the `summary` field (108 records, lines 325–432).
3. Applies the field mapping:
   - `summary` → `text_summary`
   - `key_terms` → `keywords`
   - `notes` → `reason`
   - `flags: list[str]` → `needs_human_review = len(flags) > 0`; flag values prepended to `reason` as `flags=<csv>` to preserve information
   - `enrichment_method` → dropped (`agent_stage="enrich.agent.v1"` set explicitly)
   - `enriched_at` → dropped (not in locked schema)
4. Adds missing locked fields with defaults:
   - `doc_id="BCBS"`, `scope="market-risk"`, `source_stage="enrich.lexical.v1"`, `agent_stage="enrich.agent.v1"`
   - `confidence=0.85` (default; original confidence was never captured by the drifted session)
5. Asserts uniform field set on every record; aborts on any extra/missing.

Backup created before mutation: `data/enriched/BCBS/semantic_enrichment.jsonl.bak_pre_remediation` (457 lines).

## Result

```
Total records: 457
Migrated: 108
Unchanged: 349
```

Post-migration:
- 1 distinct schema (13 locked fields), 457 records.
- 457 unique `node_id`s; no duplicates.
- 46 records flagged `needs_human_review=true` (was 21 carried + 25 derived from migration's `flags`).

## Deviations from plan

None. Followed Path 1 exactly. Defaults (`confidence=0.85`, `flags=<csv>` reason prefix) are documented and reversible via the backup if user later wants different defaults.

## Outstanding follow-ups (not addressed in this IR)

1. MAR21.8 vega/curvature re-read (deferred since session 3).
2. MAR32/MAR33 8 truncation cases (`MAR32.30, MAR33.4, MAR33.5, MAR33.12, MAR33.16, MAR33.17, MAR33.27, MAR33.37`).
3. MAR99 table-heavy nodes (`MAR99.11, MAR99.17`) — consider structured-table extractor.
4. MAR99.22 enumeration completeness check (~4.4k chars; only item (1) verified).
5. Confidence values on the 108 migrated records all default to 0.85; a review pass could recover per-record confidence by re-running the source HTML through the agent.
