# IR04 — Phase 3: Stage B authoring (schemas, validator, skill, agent, Make target)

**Status:** Awaiting approval
**Sprint:** `workspace/2026-05-24-llm-dictionary-extraction/`
**Plan reference:** `IP01-llm-dictionary-extraction.md` Phase 3
**Decision references:** `DR02-triage-then-llm-architecture.md`, `DR03-per-doc-dictionary-layout.md`

## Scope of this phase

Author the full Stage B scaffolding so a follow-up session can run the `frtb-dictionary-extractor` agent end-to-end on real candidates. No LLM call was made in this phase; Phase 3 only delivers the contract (schemas + validator), the procedure (skill), the role definition (agent file), and the operational entrypoint (`make dictionary-extract`).

IP01 originally bundled "agent dry-run on a small candidate sample" into Phase 3's acceptance criteria. We split that into a separate Phase 3.5 (`IR05`) because the dry-run is a live agent session against actual Stage A output and should not be conflated with the static authoring work in this commit. Logged here, not deferred to the retrospective.

## What was changed

### Schemas (`src/frtb_align/common/schema.py`)

- `TermCategory` enum: `metric | methodology | legal_entity | risk_factor | risk_class | instrument | regulatory_construct`.
- `ReviewStatus` enum: `auto | needs_review`.
- `SourceQuote` — `doc`, `node_id`, `quote` (verbatim citation).
- `DictionaryTerm` — `term_id`, `canonical_term`, `aliases`, `definition`, `category`, `docs`, `source_candidate_ids`, `source_quotes`, `confidence` (bounded `[0,1]`), `review_status`, `stage_version="dictionary.llm.v1"`, `hash`.
- `RejectedCandidate` — `candidate_id`, `surface`, `reason`, `stage_version`.
- `TermsRun` — per-run metadata for the index (`run_id`, `started_at`, `finished_at`, `candidates_processed`, `terms_added`, `terms_merged`, `rejected`, `agent`, `model`).
- `TermsIndex` — `doc_id`, `terms_total`, `by_category`, `by_review_status`, `source_hashes`, `stage_version`, `generated_at`, `runs[]`.

All `extra="forbid"` to match the rest of the schema module.

### Validator (`scripts/validate_dictionary_terms.py`)

Enforces the seven hard rules from the skill:

1. Every row parses against its Pydantic model.
2. Every `DictionaryTerm` has ≥1 `SourceQuote`.
3. Every `SourceQuote.quote` appears character-for-character inside some Stage A `CandidateEvidence` for the same `(doc, node_id)`.
4. Every `source_candidate_id` is a real `Candidate.candidate_id`.
5. Union of `DictionaryTerm.source_candidate_ids` and `RejectedCandidate.candidate_id` exactly equals the `candidates.jsonl` candidate-id set (no silent drops, no phantom ids).
6. `terms_index.json` parses; `terms_total` matches the `terms.jsonl` line count; `doc_id` matches the directory name.
7. Unique `term_id` per doc.

CLI: `uv run python scripts/validate_dictionary_terms.py [--doc DOC] [--dir data/dictionary]`. With `--doc`, missing `terms.jsonl` is an error (the user asked about a specific doc). Without `--doc`, missing per-doc output is reported as `pending` and exit code stays 0 (the typical pre-extraction state).

### Tests (`tests/test_dictionary_terms.py`, 11 cases)

Covers: schema round-trip, confidence bounds, empty `source_quotes` rejected by validator, non-verbatim quote rejected, silent-drop detection, rejection coverage accepted, terms_index count mismatch caught, missing-terms-with-`--doc` is error, missing-terms-without-`--doc` is pending.

### Skill (`.agents/skills/frtb-dictionary-extraction/SKILL.md`)

Authored under `.agents/skills/` (canonical source per DR02 Revisions). Sections:

- When to use / not use.
- Inputs and output contract (with explicit reference to validator-enforced rules).
- 5-step procedure: plan → batch & triage → define & categorize → write & validate (scratch dir + atomic rename) → repeat per doc.
- Category and confidence calibration guidance.
- Merge contract across runs (idempotency: reuse `term_id` for unchanged terms, append `TermsRun` to index).
- Anti-patterns (no invented aliases/definitions, no credit ratings, no silent drops, no merging across regimes without `needs_review`).
- Reporting format.

After `make install-opencode-links`, the skill is reachable as `.opencode/skills/frtb-dictionary-extraction` via symlink. Verified: link created on first run, link confirmed as `ok` on second run.

### Agent (`.opencode/agent/frtb-dictionary-extractor.md`)

Authored directly under `.opencode/agent/` (regular file, per DR02 Revisions: OpenCode does not hot-reload agent files). Frontmatter: `mode: subagent`, `edit: ask`, `bash: ask`. Body delegates the procedure to the skill and enumerates scope, operating rules, and the "no LLM client in Python" non-negotiable. Reporting line matches the skill's format.

### Make target

`make dictionary-extract` prints agent invocation instructions and then runs the validator. The target succeeds in the pre-Stage-B state thanks to the validator's `pending` mode. With `DOC=`, validation is strict for that doc.

### AGENTS.md

- Project State line updated to list Stage A as implemented and Stage B as agent-driven and still in progress.
- Commands section adds `make dictionary-extract` with explicit note about pending behavior.

## Intentionally **not** changed

- No edits to `src/frtb_align/dictionary/triage.py` or Stage A outputs.
- No edits to `src/frtb_align/align/run.py` or report template.
- No agent invocation in this phase; the dry-run is Phase 3.5.

## Verification

- `make lint` — green (ruff + strict mypy).
- `make test` — 37 passed (10 prior + 11 new validator/schema tests; one prior count was 26, now 37 because `tests/test_amdpar.py` collected too — that one is pre-existing).
- `make dictionary-extract` — prints invocation hint and reports `pending` for all four docs (exit 0).
- `bash scripts/install_opencode_links.sh` — creates `.opencode/skills/frtb-dictionary-extraction` symlink; second run prints `ok`.
- Manual sanity: validator correctly fails on synthetic non-verbatim quote, missing source quote, silent-drop, and count-mismatch inputs (covered by tests above).

## Files touched

```
AGENTS.md
Makefile
src/frtb_align/common/schema.py
scripts/validate_dictionary_terms.py   (new)
tests/test_dictionary_terms.py         (new)
.agents/skills/frtb-dictionary-extraction/SKILL.md   (new)
.opencode/agent/frtb-dictionary-extractor.md         (new)
.opencode/skills/frtb-dictionary-extraction          (new symlink)
workspace/2026-05-24-llm-dictionary-extraction/IR04-phase3-stage-b-authoring.md
```

## Ready for approval

If approved, Phase 3.5 (formerly the tail of Phase 3) begins: run the `frtb-dictionary-extractor` agent against a small candidate sample (~20 candidates across all four candidate types, drawn from BCBS market-risk for tractability), validate, and write `IR05-phase35-dry-run.md` documenting batch size, prompt sufficiency, and any contract adjustments. Then Phase 4 (full corpus run) and Phase 5 (validation + retrospective).
