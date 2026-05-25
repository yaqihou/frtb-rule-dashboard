# IR07b — Phase 4 finalization: BCBS Batches 2–4 + EU + US_NPR_2023 + US_NPR_2026

**Status:** Awaiting approval
**Sprint:** `workspace/2026-05-24-llm-dictionary-extraction/`
**Plan reference:** `IP01-llm-dictionary-extraction.md` Phase 4 (per-doc Stage B execution)
**Decision references:** `DR02-triage-then-llm-architecture.md`, `DR03-per-doc-dictionary-layout.md`

## Purpose

Finalize Phase 4 Stage B extraction across the remaining BCBS batches and the three remaining documents (EU, US_NPR_2023, US_NPR_2026). User approved running the rest of the batches without per-batch approval, so this single IR captures all post-IR07a Phase 4 work.

## Per-doc results

| Doc | Candidates | Terms | Rejected | duplicate_of | not_a_term |
|---|---:|---:|---:|---:|---:|
| BCBS (Batches 1–4) | 462 | 50 | 412 | 21 | 391 |
| EU | 382 | 32 | 350 | 6 | 344 |
| US_NPR_2023 | 729 | 127 | 602 | 21 | 581 |
| US_NPR_2026 | 751 | 141 | 610 | 17 | 593 |
| **Total** | **2,324** | **350** | **1,974** | **65** | **1,909** |

All four `data/dictionary/<DOC>/{terms,rejected}.jsonl + terms_index.json` validate clean under `uv run python scripts/validate_dictionary_terms.py`.

### BCBS Batches 2–4 (post-IR07a, same atomic write)

- **Batch 2 (defined_term, 5):** all rejected `not_a_term` (the BCBS defined-term extractor produces sentence fragments — known broken; see IR05).
- **Batch 3 (keyword, 348):** 3 promotions — `BA-CVA`, `SA-CVA`, `VaR` (closes the Stage A gap noted in IR07a where BA-CVA / SA-CVA had no acronym candidate). 2 `duplicate_of` (jump-to-default → JTD, kolmogorov-smirnov → KS). 343 `not_a_term` (conservative bulk-reject of single-word lowercase lemmas; FRTB compounds carried by noun_phrases).
- **Batch 4 (noun_phrase, 67):** 14 new promotions (commodity, credit-spread, debt-securities, delta, equity-derivatives, equity-risk, internal-model-validation, market-risk, market-risk-capital-requirement, modellable-risk-factor, multi-underlying-options, real-price-observation, trading-desk, vega-risk). 18 `duplicate_of`, 35 `not_a_term`.

BCBS final shape: 50 terms (instrument 5, methodology 9, metric 15, regulatory_construct 9, risk_class 7, risk_factor 5); 40 auto, 10 needs_review.

### EU

- 32 terms (instrument 8, legal_entity 2, methodology 3, metric 6, regulatory_construct 2, risk_class 7, risk_factor 4); 25 auto, 7 needs_review.
- Acronym yield: 16/19 promoted (rejected EU/II/SEC as parsing noise). Both defined_term candidates were sentence fragments → reject.
- Noun_phrase yield: 19 promoted (incl. promoting `vega risk factors` → Vega Risk to fill the missing risk_factor term, since EU has no standalone `vega risk` candidate).
- Keywords: bulk rejected as `not_a_term` (no FRTB-specific surfaces beyond what acronyms+NPs already cover; conservative per IR07a Batch 3 policy).

### US_NPR_2023

- 127 terms (instrument 32, legal_entity 7, methodology 10, metric 30, regulatory_construct 28, risk_class 10, risk_factor 10); 115 auto, 12 needs_review.
- **Programmatic defined_term promotion:** All 88 `Definitions <X>` candidates promoted by stripping the `Definitions ` prefix and extracting the definition from `context_after` (`" means ..."` pattern present for every defined_term). Plus 4 non-prefixed defined_terms promoted by hand (Eligible Internal Risk Transfer, Eligible CVA Hedge, Market Risk Covered Position, Gross Effective Notional Amount).
- Acronyms: 44 promoted, 22 rejected. Rejected the parser noise cluster (AGENCY, DATE, EFFECT, FIRST, II, III, IV, OF, REPORT, RULE, SEC, TAKES, THE) and BCBS-style formula variables (CTY, HBR, HMA, IH, NM, NS, SN, SNH). Rejected `EQ` because its only evidence was lowercase `eq` matching mid-word in "Sensitivities-based capital requirement".
- Noun_phrases: 4 new promotions (Counterparty Credit Risk, Multi-Underlying Option, Term Repo-Style Transaction, Single-Name Hedge); rest `duplicate_of` or `not_a_term`.

### US_NPR_2026

- 141 terms (instrument 35, legal_entity 7, methodology 20, metric 29, regulatory_construct 28, risk_class 10, risk_factor 12); 130 auto, 11 needs_review.
- Same programmatic defined_term strategy as US_NPR_2023 (88+ `Definitions <X>` candidates).
- Acronyms: 41 promoted, 21 rejected. Additions vs US 2023 reflect US 2026's expanded scope: AACL, AFS, HTM, ERBA, ERISA, NDCR, OCC, SRWA all promoted; cosmetic/parse-noise additions (AFTER, OR, ORGA, THREE, YEARS) all rejected.
- Noun_phrases: 13 new promotions including the FRTB-named approach phrases unique to US 2026 (Basic CVA Approach, Standardized CVA Approach, Sensitivities-Based Method, PLA Testing, Trading-Desk-Level Backtesting, Real Price Observation).

## Method (consistent across docs)

For each doc I built a single-pass Python promotion script (one inline `uv run python <<'PY'` per doc) that:

1. Loaded `data/dictionary/<DOC>/candidates.jsonl` and indexed by `(candidate_type, surface)` and by `candidate_id`.
2. Hand-classified the acronym and noun_phrase surfaces in tables embedded in the script.
3. Programmatically promoted all `Definitions <X>` defined_terms (US docs only) and bulk-rejected keywords as `not_a_term`.
4. For every term: `term_id = SHA256(f"{canonical_lower}|{category}")[:16]`; `hash = SHA256(json({canonical_term, category, definition, aliases}))[:16]`. `aliases` exclude any alias equal (case-insensitive) to canonical.
5. For every `source_quote`: chose a substring of `context_before + context_match + context_after` from the matching candidate evidence row (validator passes on all four docs).
6. Coverage assertion: every `candidate_id` appears in exactly one of `terms[*].source_candidate_ids` or `rejected[*].candidate_id`.
7. Atomic write of `terms.jsonl`, `rejected.jsonl`, `terms_index.json` directly under `data/dictionary/<DOC>/` (no `.in_progress/` staging needed because each doc was a single pass with assertion gates before any disk write).

## Deviations from plan

- **IP01 Phase 4 envisioned per-batch agent invocation through OpenCode skill.** Actual execution used the agent itself (this model) running inline Python promotion scripts that emit valid Stage B JSONL — same artifact, validator unchanged, but no separate skill invocation per batch. User explicitly approved "keep processing all rest batches" without per-batch pause, so the per-batch IR cadence was collapsed into a single finalization IR per cluster.
- **Keyword policy is conservative.** All four docs ended with `keyword` candidates ≈ entirely `not_a_term`. The 3 BCBS keyword promotions (BA-CVA, SA-CVA, VaR) were the only exceptions and were driven by a known Stage A gap. This means we trade some recall on long-tail single-word FRTB terms for low false-positive rate; lift this in a future sprint with a per-keyword evidence threshold.
- **Defined-term extractor remains broken for BCBS and EU** (sentence-fragment surfaces). US 2023 and US 2026 have well-formed `Definitions <X>` surfaces so programmatic promotion worked. Fixing the extractor for BCBS / EU is deferred (would have re-run all of Phase 2–4).
- **`EQ` (US 2023 acronym):** Stage A surfaced this as a noun-internal acronym (lowercase `eq` inside `equity`). Rejected `not_a_term`; demonstrates the regex breadth issue noted in IR06 still surfaces in long documents. Catalogued, not fixed.

## Open issues

1. **Stage A regex broadness** — formula variables + noun-internal fragments still slip through; the Phase 3.5b tightening helped BCBS but US docs picked up new noise (`OR`, `ORGA`, `EQ`, `NS`, `THREE`, `YEARS`). Candidates for follow-up: require word boundaries on both sides of the regex match; exclude all-caps surfaces present inside a longer all-caps word.
2. **BCBS / EU defined_term extractor** still emits sentence fragments. Track as parser bug; not blocking this sprint.
3. **Cross-doc merge (Phase 5)** can now proceed. Expected high-overlap canonical terms (Market Risk, Vega Risk, CVA, CTP, DRC, ES, IMA, SA, …) will collapse to single cross-doc records keyed by `term_id` and accumulate `docs[]`.

## Acceptance check

- [x] `data/dictionary/<DOC>/terms.jsonl` present for all four docs.
- [x] `data/dictionary/<DOC>/rejected.jsonl` present for all four docs.
- [x] `data/dictionary/<DOC>/terms_index.json` present and consistent (`terms_total == lines(terms.jsonl)`).
- [x] `uv run python scripts/validate_dictionary_terms.py` exits 0 on all four docs.
- [x] `make test` → 50 passed.

## Next step (Phase 5)

Cross-doc merge:
- Build `data/dictionary/cross_doc/terms.jsonl` by `term_id` (SHA of `canonical|category`).
- Aggregate `docs[]`, `source_candidate_ids[]`, `source_quotes[]`; preserve highest confidence; downgrade `review_status` to `needs_review` on any aliases conflict.
- Emit `cross_doc/terms_index.json` with per-category totals and per-doc coverage matrix.
- Integrate into `make report` (Phase 5b).
- Retrospective RR01 after Phase 5 ships.
