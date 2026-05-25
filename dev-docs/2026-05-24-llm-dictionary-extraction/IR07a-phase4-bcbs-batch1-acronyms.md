# IR07a — Phase 4 Batch 1: BCBS acronyms

**Status:** Awaiting approval
**Sprint:** `workspace/2026-05-24-llm-dictionary-extraction/`
**Plan reference:** `IP01-llm-dictionary-extraction.md` Phase 4 (per-doc Stage B execution)
**Decision references:** `DR02-triage-then-llm-architecture.md`, `DR03-per-doc-dictionary-layout.md`

## Purpose

First real batch of Stage B extraction against the post-Phase-3.5b BCBS candidate set. Scope: all 42 acronym candidates in `data/dictionary/BCBS/candidates.jsonl`, processed in a single session per the skill's atomic-acronym rule (acronyms are processed as a contiguous block, not paged across batches).

## Yield

- **42 candidates → 33 terms + 9 rejected.** 79% promotion rate (acronyms are the highest-signal candidate type by design).
- **Categories:** metric 13, methodology 6, regulatory_construct 6, risk_class 4, instrument 2, risk_factor 2.
- **Review status:** auto 26, needs_review 7. (No `low_confidence`.)
- **Reject reasons:** `not_a_term` 8, `duplicate_of` 1.

Promoted acronyms (canonical → surface):

| Category | Terms |
|---|---|
| metric | ACR, APL, CVA, DRC, ES, HPL, IMCC, JTD, LGD, RRAO, RTPL, SCVA + Aggregate Capital Requirement |
| methodology | IMA, IRB, KS, PLA, RFET, SA |
| regulatory_construct | CTP, HY, IG, NMRF, NR, RW |
| risk_class | CCR, CSR, FX, GIRR |
| instrument | CDS, LCDX |
| risk_factor | LIBOR, WTI |

Rejected:

| Surface | Reason | Note |
|---|---|---|
| BA | not_a_term | Prefix in BA-CVA only; underlying BA-CVA term not surfaced (Stage A gap, see Open issues) |
| CTY, DS, HBR, HMA, IH, SNH | not_a_term (×6) | Formula variables/scalars caught by the `[A-Z]{2,6}` regex |
| EQ | not_a_term | Fragment of "equity" inside compound captures |
| NMR | duplicate_of:`<NMRF term_id>` | Prefix fragment within "NMRF" |

## Evidence-grounding strategy

Each promoted term carries exactly one `source_quote`, selected to maximise definitional content within the candidate's own captured evidence. Hierarchy used (in order of preference):

1. **Explicit "Terminology for X" defining sentences** when present (CVA, ES, JTD, APL, HPL, RTPL, PLA). These give confidence ≥ 0.9 and `auto`.
2. **Inline parenthetical expansion** like "non-modellable risk factor (NMRF)" or "internal ratings-based (IRB) approach" (NMRF, IRB, IMA, IG, HY, NR, KS, RRAO, LGD, LIBOR, WTI, FX). Confidence 0.85–0.95 and `auto`.
3. **Functional/structural use** for terms whose evidence does not include a parenthetical definition in this candidate's evidence window — e.g. CSR section headers, RW formula context, SA prefix in SA-CVA. These are promoted but marked `needs_review` (confidence 0.6–0.75) to flag that the supporting quote is weaker than ideal.

The 7 `needs_review` rows are: **CCR, CSR, LCDX, PD, RW, SA, SCVA**. In every case the canonical term is well-attested across FRTB literature, but the *captured* evidence in this candidate's `evidence[]` array is either a formula-variable usage (RW, SCVA), a section header without an inline expansion (CSR), a prefix-only mention (SA in SA-CVA), or a single weak occurrence (LCDX, PD). The downstream reviewer should either upgrade the quote against the full source HTML or accept the current quote as documentary anchor.

## Stage A defects re-confirmed

Phase 3.5 surfaced several Stage A weaknesses and Phase 3.5b fixed acronym deny-lists for credit-ratings and ISO currencies. Batch 1 confirms three additional Stage A patterns that survived 3.5b:

- **Formula-variable acronyms** (CTY, DS, HBR, HMA, IH, SNH) leak through the `[A-Z]{2,6}` filter because they appear as standalone uppercase tokens in formula context. Stage A has no way to distinguish them from real acronyms without parsing the surrounding LaTeX/SVG. Rejected as `not_a_term`; not adding a deny-list for these in this sprint because the set is per-document and naming any specific token risks false-rejecting real terms in another document.
- **Greedy prefix matches** (NMR ⊂ NMRF) — a real acronym contains a shorter substring that also passes `[A-Z]{2,6}`. Caught at extraction time and resolved via `duplicate_of:<term_id>`.
- **Compound-token fragments** (EQ from "equity" within "Delta equity spot" / "EQUity"-style mid-word matches). Rejected as `not_a_term`; the root cause is the regex matching uppercase runs inside mixed-case tokens. Worth revisiting in a future Stage A iteration.

## Output layout

- `/tmp/frtb-batch1/BCBS/` — validator-ready scratch (42-row `candidates.jsonl` subset + `terms.jsonl` + `rejected.jsonl` + `terms_index.json`). Validator passes: `ok BCBS: terms validated`.
- `data/dictionary/BCBS/.in_progress/` — incremental per-doc draft (`terms.jsonl`, `rejected.jsonl`, `STATUS.txt`). This directory is intentionally *not* validated end-to-end yet because the project-level `data/dictionary/BCBS/candidates.jsonl` has 462 rows and only 42 are covered by this batch; running the validator against the project layout would fail the coverage rule. The `STATUS.txt` documents the partial state and forbids atomic-rename until all 462 candidates are processed.

This split matches the skill's "atomic rename at doc-end" pattern: incremental work accumulates under `.in_progress/`, and only when a full doc is complete does the `.in_progress/` content move into place atomically.

## Validation

```
$ uv run python scripts/validate_dictionary_terms.py --doc BCBS --dir /tmp/frtb-batch1
ok   BCBS: terms validated
```

All seven validator rules satisfied: ≥1 source_quote per term, every quote verbatim in candidate evidence for the matching `(doc, node_id)`, every candidate_id covered by either `source_candidate_ids` of some term or by `rejected.jsonl`, `terms_index.terms_total` matches row count, all `term_id` values unique.

## Deviations from plan

- **Atomic-rename deferred.** The skill anticipates per-doc terms landing under `data/dictionary/<DOC>/`; Batch 1 lands under `.in_progress/` because the doc is not yet fully processed. This matches the skill's intent (atomic rename) but is the first time we have observable per-batch state. Future batches in this doc will append to `.in_progress/{terms,rejected}.jsonl`.
- **No new tests.** Batch 1 is data, not code. Existing 50 tests still pass; no schema or validator changes were made.

## Open issues / carry-over

- **BA-CVA / SA-CVA not surfaced as their own acronyms.** Stage A only captures the BA and SA prefixes; the hyphenated compound never enters the candidate stream. Adding hyphen-aware acronym extraction is a Stage A enhancement deferred to a future sprint.
- **5 BCBS defined_term candidates are sentence fragments** (per Phase 3.5 finding). Batch 2 will process them; the expected outcome is 5 × `not_a_term` rejections plus an explicit Stage A bug ticket carried into the retrospective.
- **Mass keyword + noun_phrase batches (Batches 3–N) not yet planned.** 348 keywords + 67 noun_phrases ≈ 13–17 batches at skill-recommended 25–30/batch. Planning approach TBD with Vimacs before starting.

## Next steps

1. Commit `data/dictionary/BCBS/.in_progress/` + this IR.
2. Pause for approval, then Batch 2 (5 defined_terms — known broken, near-certain all rejects).
3. After Batch 2, decide pacing for keyword + noun_phrase batches (likely one batch per session, manual skill walk-through, with intermediate commits to `.in_progress/`).
