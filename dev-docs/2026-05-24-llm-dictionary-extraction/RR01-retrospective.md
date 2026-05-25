# RR01 — Sprint Retrospective: LLM-powered Dictionary Extraction

- **Sprint:** `2026-05-24-llm-dictionary-extraction`
- **Duration:** 2026-05-24 → 2026-05-25
- **Status:** ✅ Complete
- **Outcome:** Replaced regex dictionary with a triage + agent-extracted + cross-doc-merged pipeline across BCBS, US_NPR_2023, US_NPR_2026, EU.

## Final deliverables

| Layer | Artifact |
|---|---|
| Decisions | DR01 (deprecate regex), DR02 (triage + LLM split), DR03 (per-doc layout) |
| Plan | IP01 (6 phases, IR checkpoints) |
| Implementation records | IR01–IR08 (one per phase / sub-phase) |
| Stage A code | `src/frtb_align/dictionary/triage.py` |
| Stage B harness | `.agents/skills/frtb-dictionary-extraction/SKILL.md`, `.opencode/agent/frtb-dictionary-extractor.md`, `scripts/validate_dictionary_terms.py` |
| Stage C code | `src/frtb_align/dictionary/merge.py` |
| Schemas | `Candidate`, `CandidateEvidence`, `DictionaryTermLLM`, `SourceQuote` in `common/schema.py` |
| Outputs | `data/dictionary/{BCBS,EU,US_NPR_2023,US_NPR_2026}/{terms,rejected}.jsonl + terms_index.json` + `data/dictionary/cross_doc/{terms,terms_index}.{jsonl,json}` |
| Tests | 50 → 54 passing (+24 triage, +11 terms validator, +4 merge) |
| Make targets | `dictionary-triage`, `dictionary-extract`, `dictionary-merge` |

## Final numbers

| Layer | BCBS | EU | US23 | US26 | Cross-doc |
|---|---|---|---|---|---|
| Stage A candidates | 462 | 382 | 729 | 751 | — |
| Stage B terms (kept) | 50 | 32 | 127 | 141 | 200 merged |
| Stage B rejected | 412 | 350 | 602 | 610 | — |
| `auto` / `needs_review` | 40/10 | 25/7 | 115/12 | 130/11 | 157/43 |

Universal terms (4 docs): Commodity Risk, Credit Spread Risk, Default Risk Charge, Delta Risk, Equity Risk, LGD, Market Risk, Vega Risk.

## What went well

- **Triage + agent split (DR02) held up end-to-end.** Stage A produced a tight, evidence-rich candidate set; the agent loop was bounded enough to run all four docs in a single sprint. The contract (`candidates.jsonl` in, `terms.jsonl`+`rejected.jsonl` out, validator-checked) gave a clean checkpoint surface.
- **Per-doc layout (DR03).** Avoided global merge conflicts during Phase 4 and made review trivially diff-able per regime.
- **Deterministic `term_id`.** Hashing `canonical.lower() + "|" + category` meant Phase 5 merge was a pure group-by with no LLM in the loop. 8 universal terms collapsed correctly on first run.
- **Validator-first authoring.** The Pydantic + substring-quote validator caught fabricated quotes and schema drift while the agent was still producing batches; cheap and catches real bugs.
- **Phase-gate IRs.** Each IR captured deviations at the time they happened (e.g. promoting Vega Risk from a noun-phrase candidate when no standalone existed) rather than discovering them in retrospect.

## What went wrong / friction

- **Stage A over-broad on acronyms.** Many parse-noise tokens (`AGENCY`, `DATE`, `OF`, `THE`, …) and formula-variable acronyms (`CTY`, `HBR`, `IH`, …) entered Phase 4 as candidates and had to be bulk-rejected as `not_a_term`. Tightening was deferred — see follow-ups.
- **`defined_term` extractor regression on BCBS/EU.** Emits sentence fragments rather than the defined surface form. Worked around by ignoring `defined_term` candidates from BCBS/EU and relying on acronym/noun-phrase paths. Bug is real and untracked.
- **Enrichment-keyword path was mostly noise.** Only BA-CVA / SA-CVA / VaR were promoted from keyword candidates. The keyword channel survived but earned little.
- **Sprint folder didn't keep semantic-enrichment artifacts in scope.** Side-car JSONL files under `data/enriched/BCBS/semantic_enrichment*.jsonl` are from a parallel agent-driven path and got mixed into the working tree; they were carefully excluded from Phase 5 commits but the boundary needs to be drawn earlier in future sprints.
- **No `.in_progress/` staging used after Batch 1.** Original IP01 envisioned per-batch staging directories. In practice a single full-coverage promotion script per doc was faster and lower-risk; the IP was technically deviated from, logged in IR07b.

## Lessons learned

1. **Evidence floor + acronym/defined-term auto-pass is the right policy.** It catches genuine domain vocabulary without flooding the dictionary with low-confidence noise. Keep this.
2. **Pure-Python merge with `needs_review` flag beats LLM-based canonicalization** for this volume (200 terms). Flagging canonical-form disagreements is enough; let humans decide the canonical form during legal review.
3. **Validator scripts pay for themselves the first time the agent fabricates a quote.** Substring check on `context_before + context_match + context_after` is cheap and decisive.
4. **`make dictionary-extract` as a validator-only target** (never invokes an LLM) is a good pattern: it gives the orchestrator agent something to call without putting LLM execution into the Python package. Worth replicating for other stages.
5. **One agent batch per scope/category** worked better than mixed batches — fewer schema slip-ups, easier reviewer mental model.

## Carry-forward / follow-ups (not in this sprint)

1. **Stage A acronym tightening** — exclude formula-variable tokens via a deny-list from the math/SVG regions; drop ALL-CAPS tokens that occur only in section headings.
2. **Fix `defined_term` extractor for BCBS/EU** — currently emits sentence fragments instead of the defined surface.
3. **Cross-doc dictionary → align stage integration** — feed `cross_doc/terms.jsonl` as a controlled vocabulary to BM25 enrichment or as exact-match anchors. New sprint.
4. **Human review of `needs_review` set (43 cross-doc terms).** Triage canonical-form disagreements and per-doc Stage B reviewer flags.
5. **Consider an `aliases` normalizer** for downstream search (plural collapse, hyphen normalization) without losing the verbatim member surfaces.
6. **Skill / agent file convention** worked; consider standardizing the `.agents/skills/<n>/` ↔ `.opencode/skills/<n>/` symlink pattern for other LLM stages in `AGENTS.md` global policy.

## Metric: did the sprint match its plan?

- Phases delivered: 0, 1, 2, 3, 3.5, 3.5b, 4 (×4 docs), 5 — IP01 had 6 phases; expanded to 9 IRs due to mid-flight tightening, but no scope creep.
- All acceptance criteria in IP01 met (validator green, tests passing, cross-doc index emitted).
- No production code rolled back; no test regressions.
- Time-to-merge: ~2 days; within rough expectation.

**Sprint closed.**
