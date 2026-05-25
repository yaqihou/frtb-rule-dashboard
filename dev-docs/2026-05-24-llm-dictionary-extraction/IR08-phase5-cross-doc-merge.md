# IR08 — Phase 5: Cross-Doc Dictionary Merge

**Status:** ✅ complete
**Date:** 2026-05-25
**Sprint:** `workspace/2026-05-24-llm-dictionary-extraction/`
**Plan reference:** IP01 §Phase 5

## Scope

Collapse the four per-doc Stage B dictionaries
(`data/dictionary/{BCBS,EU,US_NPR_2023,US_NPR_2026}/terms.jsonl`) into a single
cross-doc dictionary at `data/dictionary/cross_doc/`, keyed by deterministic
`term_id`. Pure Python; no LLM, no manual edits.

## What was built

- `src/frtb_align/dictionary/merge.py` — new module exposing `build_cross_doc(root)`
  and a `main()` entry point. Group rules:
  - Group by `term_id` (`sha256(canonical.lower() + "|" + category)[:16]`).
  - Category conflict for the same `term_id` raises (cannot happen with the
    current hash inputs, defensive check only).
  - Canonical: most-frequent `canonical_term` across members; ties broken
    lexicographically. Non-canonical canonicals demoted to aliases.
  - Aliases: union of all member aliases minus canonical.
  - Definition: highest-confidence member's `definition`;
    `primary_definition_doc` records the source; `per_doc_definitions` retains
    each member's text.
  - Confidence: max across members.
  - `review_status`: `needs_review` if any member is `needs_review` OR canonical
    forms diverge; else `auto`.
  - `source_candidate_ids` and `source_quotes` concatenated, deduped on identity.
  - `docs`: sorted union of contributing docs.
  - `hash`: recomputed over merged payload.
- `Makefile`: `dictionary-merge` target.
- `src/frtb_align/report/run.py`: `_dictionary_summary` now surfaces per-doc
  Stage B counts and cross-doc merge index; template renders both sections.
- `tests/test_dictionary_merge.py`: 4 unit tests covering collapse,
  unique-preservation, summary correctness, and primary-definition selection.

## Outputs

`data/dictionary/cross_doc/`:
- `terms.jsonl` — 200 merged terms.
- `terms_index.json` — summary below.

```
terms_total: 200
by_category: {instrument: 46, legal_entity: 10, methodology: 29,
              metric: 47, regulatory_construct: 41, risk_class: 12,
              risk_factor: 15}
by_review_status: {auto: 157, needs_review: 43}
by_doc_count: {1: 80, 2: 98, 3: 14, 4: 8}
per_doc_coverage:
  BCBS:        50 terms, 20 shared
  EU:          32 terms, 17 shared
  US_NPR_2023: 127 terms, 116 shared
  US_NPR_2026: 141 terms, 117 shared
```

**Universal terms (present in all 4 docs):**
Commodity Risk, Credit Spread Risk (CSR), Default Risk Charge (DRC),
Delta Risk, Equity Risk, Loss Given Default (LGD), Market Risk,
Vega Risk (VR, vega risk factors).

Sanity check confirms merger handled case-insensitive collapse, e.g.
`Vega Risk` (BCBS) ⊕ `vega risk factors` (EU promoted noun phrase) →
single term with `VR` alias and `needs_review` flag because canonicals
diverge.

## Validation

- `make dictionary-merge` runs in ~5ms; deterministic; emits `stage_started` /
  `stage_finished` log lines.
- `make test`: 54 passed (was 50; +4 merge tests).
- `make lint`: clean.
- `make report`: dictionary section now lists per-doc counts and cross-doc
  rollups; visual check of `reports/latest.html` confirms rendering.

## Deviations from IP01

- IP01 §Phase 5 anticipated potentially manual canonicalization edits.
  Outcome: not needed; the deterministic policy + `needs_review` flag for
  canonical-form disagreements is sufficient first pass. 43 of 200 terms are
  flagged for review (any member is `needs_review`, or canonical forms differ);
  this is a downstream legal-review surface, not an automation gap.
- IP01 hinted at additional alias-normalization (e.g. de-pluralization).
  Skipped intentionally — aliases are preserved verbatim as members provided
  them; downstream tools can normalize without losing the original surface.

## Carry-forward / follow-ups

- 80 single-doc terms include all programmatically-promoted
  `Definitions <X>` entries from US NPR docs; many are US-specific and
  expected to remain unmerged. No action required.
- Cross-doc dictionary is now ready to feed the alignment stage as a
  controlled vocabulary; integration is out of scope for this sprint and
  belongs to a future alignment-quality sprint.
- Phase 6 (Retrospective RR01) is the only remaining sprint item.
