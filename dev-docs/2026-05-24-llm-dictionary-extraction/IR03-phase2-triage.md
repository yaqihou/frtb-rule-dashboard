# IR03 — Phase 2: Deterministic Triage (Stage A)

**Status:** Awaiting approval
**Sprint:** `workspace/2026-05-24-llm-dictionary-extraction/`
**Plan reference:** `IP01-llm-dictionary-extraction.md` Phase 2
**Decision references:** `DR01-deprecate-regex-dictionary.md`, `DR02-triage-then-llm-architecture.md`

## Scope of this phase

Land Stage A of the new dictionary pipeline: a pure-Python, deterministic triage step that emits candidate term surfaces (with evidence) for every in-scope FRTB doc. Stage A is the input feeder for Stage B (LLM extraction, Phase 3). No LLM call is made; nothing in `src/frtb_align/` imports an LLM SDK.

## What was changed

### Schema (`src/frtb_align/common/schema.py`)

- Added `CandidateType` enum: `acronym | defined_term | keyword | noun_phrase`.
- Added `CandidateEvidence` (doc, node_id, context_before, context_match, context_after).
- Added `Candidate` (candidate_id, surface, candidate_type, proposed_expansion, docs, occurrence_count, evidence, evidence_truncated, stage_version, hash).
- Added `DroppedCandidate` (same surface/type/docs plus `reason`).
- Added `CandidatesIndex` (per-doc summary written to `candidates_index.json`).
- `stage_version` literal pinned to `"dictionary.triage.v1"`.

### Triage implementation

- `src/frtb_align/dictionary/__init__.py` re-exports `triage_doc`.
- `src/frtb_align/dictionary/__main__.py` CLI dispatcher: `python -m frtb_align.dictionary triage [--doc DOC]`; with no `--doc`, runs all four docs.
- `src/frtb_align/dictionary/triage.py` (~550 lines):
  - Reads `data/enriched/<DOC>/<scope>.jsonl` for in-scope scopes (`market-risk`, `cva`, `other`) and the matching parsed JSONL for acronym pattern scanning.
  - Four candidate sources, in priority order:
    1. **acronym** — regex `[A-Z]{2,6}` plus inline expansion patterns (`<Phrase> (ACRONYM)` and `ACRONYM (<expansion>)`); leading/trailing stopwords trimmed from captured expansions.
    2. **defined_term** — `EnrichedNode.definitions`.
    3. **keyword** — `EnrichedNode.keywords`.
    4. **noun_phrase** — spaCy `en_core_web_sm` noun chunks from `text_summary` only (NOT `heading` — heading bleed caused "Administrative Law Matters…" noise in earlier drafts). NER + lemmatizer disabled; pipeline loaded via `@lru_cache` singleton.
  - Noun-phrase filter: 2–5 tokens, no token in stopword set, no start/end stopword, must contain ≥1 alphabetic char.
  - Evidence: ±200 chars sentence-clipped from parsed `text`, max 5 evidence rows per candidate, round-robin across docs for cross-doc surfaces; `evidence_truncated` set when capped.
  - Evidence floor: `acronym` and `defined_term` auto-pass; `keyword` and `noun_phrase` require either cross-doc support OR `occurrence_count >= 3` in a single doc.
  - Dedup across sources: higher-priority `candidate_type` wins on collision by lowercase surface.
  - Deterministic ordering (sorted by surface) and SHA256 hashes per candidate + per source file recorded in `candidates_index.json`.

### Tests (`tests/test_dictionary_triage.py`, 11 cases)

- Stopword rejection at phrase start/end.
- spaCy noun-phrase extraction smoke (`trading desk`, `liquidity horizon`, `modellable risk factor`).
- Acronym extraction with inline expansion (`Expected Shortfall (ES)`), confirms `proposed_expansion` trim.
- Evidence-floor drops singleton keyword/noun_phrase in single doc.
- `defined_term` always passes the floor regardless of count.
- Determinism: two runs over the same input produce byte-identical `candidates.jsonl`.
- Generated candidates round-trip through `Candidate`/`DroppedCandidate` Pydantic models.
- `commentary` scope is skipped end-to-end.
- `CandidateType` enum round-trips from string.

### Build / tooling

- `pyproject.toml`: added `spacy` and pinned `en-core-web-sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl` via `uv add`.
- `Makefile`: added `dictionary-triage` target with `DOC=` support; `.PHONY` updated.
- `AGENTS.md`: Project State line updated — pipeline stages list now includes `dictionary-triage (Stage A)` and notes Stage B is still in progress.

### Generated outputs

Per-doc layout (see Deviations): `data/dictionary/<DOC>/{candidates.jsonl, candidates_dropped.jsonl, candidates_index.json}`.

Kept / dropped counts after the final triage run:

| Doc | acronym | defined_term | keyword | noun_phrase | kept total | dropped total |
|---|---:|---:|---:|---:|---:|---:|
| BCBS | 53 | 5 | 347 | 112 | 517 | 1,454 |
| EU | 19 | 2 | 304 | 88 | 413 | 721 |
| US_NPR_2023 | 68 | 91 | 476 | 169 | 804 | 1,546 |
| US_NPR_2026 | 64 | 93 | 483 | 163 | 803 | 1,459 |
| **Total** | **204** | **191** | **1,610** | **532** | **2,537** | **5,180** |

For context, the retired regex stage produced 5,043 rows in a single global file; Stage A produces 2,537 *per-doc* candidates (with explicit evidence) that Stage B will distill into the final cross-doc term list.

## Deviations from plan

1. **Per-doc output layout** instead of DR02's single combined `data/dictionary/candidates.jsonl`. Rationale: matches the existing `data/parsed/<DOC>/` and `data/enriched/<DOC>/` convention, makes per-doc reruns cheap (`make dictionary-triage DOC=BCBS`), and keeps Stage B agent prompts naturally scoped to one doc at a time. DR02 should be amended in a short DR03 note before Phase 3.
2. **Noun-phrase extractor uses spaCy** (`en_core_web_sm`) rather than the pure-Python POS-light heuristic sketched in DR02. Rationale: user choice during phase kickoff; spaCy gives substantially cleaner noun chunks for legal text with negligible runtime cost on these doc sizes. Added as a hard dependency in `pyproject.toml`.
3. **Acronym auto-pass on evidence floor.** DR02 originally applied the floor uniformly; we relax it for acronym + defined_term because both are high-precision sources. Single-occurrence acronyms still cost Stage B essentially nothing (LLM rejects ratings like `AA` immediately) and the loss of recall from filtering them out was larger than the cost. Recorded here, not in DR02.

## Observations / follow-ups (out of scope this phase)

- BCBS shows only 5 `defined_term` candidates vs. US NPR 2023's 91. Root cause: enrichment stage's definition extractor extracts strong patterns from Federal Register prose but very few from BCBS's terser style. Pre-existing limitation noted in DR02; addressing it would belong to a separate enrichment-tuning sprint.
- Triage currently catches credit-rating acronyms (`AA`, `BBB`) as `acronym` candidates. Acceptable: Stage B LLM will reject them by category, and they cite real evidence so they are not noise in the triage pipeline itself.
- spaCy model wheel is pinned by URL; if Python upgrades past 3.12 the wheel filename must change. Documented in the dependency declaration.

## Verification

- `make lint` — `ruff` and strict `mypy` on `common`+`parse`: green.
- `make test` — 26 passed (15 prior + 11 new triage tests).
- `make dictionary-triage` — all four docs produced expected files with the counts tabulated above.
- Spot-checked a few `candidates.jsonl` rows for evidence clipping, acronym expansion, hash format.

## Files touched

```
AGENTS.md
Makefile
pyproject.toml
uv.lock
src/frtb_align/common/schema.py
src/frtb_align/dictionary/__init__.py
src/frtb_align/dictionary/__main__.py
src/frtb_align/dictionary/triage.py
tests/test_dictionary_triage.py
data/dictionary/BCBS/{candidates.jsonl, candidates_dropped.jsonl, candidates_index.json}
data/dictionary/EU/{...}
data/dictionary/US_NPR_2023/{...}
data/dictionary/US_NPR_2026/{...}
```

## Ready for approval

If approved, Phase 3 begins: author `.agents/skills/frtb-dictionary-extraction/SKILL.md` (+ symlink into `.opencode/skills/`) and `.opencode/agent/frtb-dictionary-extractor.md` (regular file), wire `make dictionary-extract` as an agent-driven entrypoint, and define the `terms.jsonl` schema + merge protocol per DR02 §4.
