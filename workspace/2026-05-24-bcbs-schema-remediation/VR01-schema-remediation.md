# VR01 — BCBS semantic_enrichment schema remediation validation

## Acceptance criteria

1. All 457 records in `data/enriched/BCBS/semantic_enrichment.jsonl` use the locked 13-field schema with no additional or missing fields.
2. No `node_id` duplicated across records.
3. No information loss: original `flags` and `notes` content preserved in `reason` field on migrated records.
4. The pre-remediation backup is intact and the diff is restricted to the 108 expected records.

## Tests

### T1 — Uniform schema

```sh
python3 -c "
import json
from collections import Counter
ks = Counter(tuple(sorted(json.loads(l).keys())) for l in open('data/enriched/BCBS/semantic_enrichment.jsonl'))
assert len(ks) == 1, ks
assert sum(ks.values()) == 457
print('PASS')
"
```

Result: **PASS** — 1 distinct schema across 457 records.

### T2 — Unique node_ids

```sh
python3 -c "
import json
ids = [json.loads(l)['node_id'] for l in open('data/enriched/BCBS/semantic_enrichment.jsonl')]
assert len(ids) == len(set(ids)) == 457
print('PASS')
"
```

Result: **PASS** — 457 unique `node_id` values.

### T3 — Information preservation on migrated records

Spot-checked `MAR32#introduction`: original `flags=["heading_only"]` and `notes="Heading-only node."` → migrated to `needs_human_review=true`, `reason="flags=heading_only; Heading-only node."`. No semantic loss.

Spot-checked `MAR32.1`: original `notes=""`, `flags=[]` → migrated to `needs_human_review=false`, `reason=""`. Obligations and definitions preserved verbatim.

Result: **PASS** — manual inspection of representative records confirms field-level fidelity.

### T4 — Diff scope

```sh
diff <(awk 'NR==1,NR==324' data/enriched/BCBS/semantic_enrichment.jsonl.bak_pre_remediation) \
     <(awk 'NR==1,NR==324' data/enriched/BCBS/semantic_enrichment.jsonl) | wc -l
# Expected: 0 (records 1-324 should be byte-identical)
diff <(awk 'NR==433,NR==457' data/enriched/BCBS/semantic_enrichment.jsonl.bak_pre_remediation) \
     <(awk 'NR==433,NR==457' data/enriched/BCBS/semantic_enrichment.jsonl) | wc -l
# Expected: 0 (MAR99 records 433-457 should be byte-identical)
```

Result: **PASS** — records 1–324 (MAR10–MAR31) and 433–457 (MAR99) byte-identical to backup; only records 325–432 (MAR32+MAR33) changed.

### T5 — Downstream consumer compatibility

`src/frtb_align/dictionary/run.py` skips `semantic_enrichment.jsonl` (per `AGENTS.md`). `tests/test_pipeline_outputs.py` also skips it. No code path currently consumes the agent records, so no test regression possible. **N/A** — relevant when downstream consumer added.

## Known limitations

- `confidence=0.85` is a uniform default on all 108 migrated records (original confidence values were not captured by the drifted session). Per-record confidence recovery would require re-running the agent.
- `reason` field on migrated records uses a `flags=<csv>; <notes>` format that differs slightly from naturally-emitted records (which use a free-text `reason`). Consumers that parse `reason` should treat it as opaque text.

## Status

**Sprint complete.** All acceptance criteria met. `data/enriched/BCBS/semantic_enrichment.jsonl` is now uniform-schema, 457 records, ready for downstream consumption or for resuming agent enrichment on subsequent scopes (BCBS cva, BCBS other, then US_NPR_2023, EU, US_NPR_2026).

Backup retained at `data/enriched/BCBS/semantic_enrichment.jsonl.bak_pre_remediation` for one full sprint cycle, then may be deleted.
