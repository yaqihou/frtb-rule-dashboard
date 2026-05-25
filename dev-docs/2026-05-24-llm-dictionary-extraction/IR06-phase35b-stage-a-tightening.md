# IR06 — Phase 3.5b: Stage A tightening (deny-lists + noun-phrase filters)

**Status:** Awaiting approval
**Sprint:** `workspace/2026-05-24-llm-dictionary-extraction/`
**Plan reference:** Follow-up to `IR05-phase35-stage-b-dryrun.md`, not in the original IP01
**Decision references:** `DR02-triage-then-llm-architecture.md` (Stage A bullet 5)

## Purpose

Apply the three Stage A quick wins recommended by the Phase 3.5 dry-run (IR05) before running the full Stage B agent extraction. Goal: remove deterministic false-positive sources so the agent's `rejected.jsonl` reflects only real judgment calls, not pattern bugs.

## Changes

### `src/frtb_align/dictionary/triage.py`

- **Acronym deny-lists.** New module-level frozensets `CREDIT_RATING_DENYLIST` (base codes `AAA`, `AA`, `A`, `BBB`, `BB`, `B`, `CCC`, `CC`, `C`, `D` — punctuated variants like `AA-`/`BBB+` are split out by tokenization so the base set covers them) and `ISO_CURRENCY_DENYLIST` (28 ISO 4217 codes commonly appearing as reporting-currency enumerations: `AUD`, `BRL`, `CAD`, `CHF`, `CNH`, `CNY`, `DKK`, `EUR`, `GBP`, `HKD`, `IDR`, `INR`, `JPY`, `KRW`, `MXN`, `MYR`, `NOK`, `NZD`, `PLN`, `RUB`, `SAR`, `SEK`, `SGD`, `THB`, `TRY`, `TWD`, `USD`, `ZAR`). Union published as `ACRONYM_DENYLIST`. Filter applied at all three acronym entry points: `EXPANSION_AFTER_RE`, `EXPANSION_BEFORE_RE`, and the bare-acronym haystack pass.
- **Noun-phrase filter: digit-leading.** `DIGIT_LEADING_RE = re.compile(r"^\d")` rejects phrases whose first token starts with a digit (catches `1 year`, `2 percentage point`, `30 day`, etc.).
- **Noun-phrase filter: mixed-case across tokens.** New helper `_has_mixed_case_tokens(tokens)` rejects phrases that combine lowercase-leading and uppercase-leading tokens (catches `application Banks`) or that contain intra-token camelCase (catches `riskWeight`). Real English noun phrases are consistently lowercase (`trading desk`) or consistently Title Case (`Trading Desk`); mixed signals a parse artefact.

### `.agents/skills/frtb-dictionary-extraction/SKILL.md`

Added one anti-pattern bullet: do not promote a term that is only mentioned inside another candidate's surface. Symlink under `.opencode/skills/` automatically reflects the edit (no `install-opencode-links` rerun needed).

### `tests/test_dictionary_triage.py`

- `test_acronym_denylist_drops_credit_ratings` — parametrized over `AAA`, `AA`, `BBB`, `CCC`, `D`.
- `test_acronym_denylist_drops_iso_currencies` — parametrized over `AUD`, `USD`, `EUR`, `JPY`, `CAD`.
- `test_acronym_denylist_does_not_drop_real_terms` — regression guard for `ACR`, `APL`, `HPL`, `ES`, `DRC`, `GIRR`, `FRTB`, `PLA`.
- `test_noun_phrase_filter_rejects_digit_leading` — `1 year`, `2 percentage point`.
- `test_noun_phrase_filter_rejects_camelcase_mid` — `application Banks`.

## Verification

- `make lint`: green (ruff + strict mypy).
- `make test`: 50 passed (was 37; +13 includes parametrized cases).
- `make dictionary-triage`: green; new per-doc kept counts below.
- Spot check on BCBS: `AA`/`AAA`/`AUD` no longer present as acronyms; `APL`/`ACR`/`CVA`/`GIRR`/`ES` still present. `1 year`/`1 percentage point`/`application Banks` no longer present as noun_phrases; `balance sheet` still present (a legitimate candidate, which the agent may still reject as `not_a_term`).

## Candidate-count impact

| Doc | Before | After | Δ total | Δ acronym | Δ noun_phrase |
|---|---:|---:|---:|---:|---:|
| BCBS | 517 | 462 | −55 | 53 → 42 (−11) | 112 → 67 (−45) |
| EU | 413 | 382 | −31 | 19 → 19 (0) | 88 → 57 (−31) |
| US_NPR_2023 | 804 | 729 | −75 | 68 → 66 (−2) | 169 → 96 (−73) |
| US_NPR_2026 | 803 | 751 | −52 | 64 → 62 (−2) | 163 → 113 (−50) |
| **Total** | **2,537** | **2,324** | **−213 (−8.4%)** | 204 → 189 (−15) | 532 → 333 (−199) |

`defined_term` and `keyword` counts are unchanged in every doc (filters do not touch those paths). BCBS acronym drop of 11 is mostly the credit-rating deny-list (10 base codes plus `AUD`). EU is interest-rate-currency-heavy in MAR21/MAR50 but the EU CRR text apparently doesn't reach the bare acronyms here; the 0 drop is consistent with that. US docs lose 2 acronyms each (presumably `AUD`, `USD`, or `BBB`-style ratings appearing fewer times). The bulk of the reduction is in noun_phrases, where parse artefacts dominated.

## Why this matters for Phase 4

Each removed false positive is one fewer `rejected.jsonl` row the agent must write, which means fewer batches and a cleaner audit trail. More importantly, removing **systematic** false positives makes the remaining `rejected.jsonl` content meaningful: every rejection in Phase 4 will represent a real judgment call (ambiguous evidence, generic English term, sentence-fragment defined_term, etc.) rather than a deterministic bug.

## Known limitations carried forward

- **BCBS `defined_term` extractor still produces sentence fragments.** All 5 BCBS defined_terms remain garbage (`that`, `This`, etc.). Fixing requires rewriting the BCBS definitions parser, which is out of scope for this sprint and remains a known Stage A defect for the retrospective.
- **`keyword` extractor still surfaces ordinary English commons.** Filtering single-token English commons aggressively risks dropping legitimate FRTB keywords; deferred until a real false-positive rate is measured against agent rejections in Phase 4.
- **Acronym deny-list is base-rating-only.** Variants with `+`/`-` suffixes get filtered by tokenization (`AA+` becomes `AA` after stripping the symbol). If a doc uses these consistently in `AAA-rated`-style hyphenated forms that survive tokenization, they'd slip through. Not observed in current corpus; revisit if Phase 4 surfaces examples.

## Files touched

```
src/frtb_align/dictionary/triage.py
tests/test_dictionary_triage.py
.agents/skills/frtb-dictionary-extraction/SKILL.md
workspace/2026-05-24-llm-dictionary-extraction/IR06-phase35b-stage-a-tightening.md
data/dictionary/{BCBS,EU,US_NPR_2023,US_NPR_2026}/{candidates,candidates_dropped}.jsonl, candidates_index.json
```

## Ready for approval

If approved, next phase is Phase 4: agent-driven Stage B extraction on the full BCBS corpus (462 candidates) using the `frtb-dictionary-extractor` skill. Output lands in `data/dictionary/BCBS/{terms,rejected}.jsonl, terms_index.json`. Acceptance: validator passes (`make dictionary-extract DOC=BCBS`), `terms.jsonl` contains the canonical FRTB metrics/methodologies/risk classes expected for the BCBS market-risk framework, and per-batch IR (or one consolidated IR07) documents term yield and any further contract adjustments.
