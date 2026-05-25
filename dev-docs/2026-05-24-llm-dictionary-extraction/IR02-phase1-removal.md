# IR02 — Phase 1: Regex Dictionary Stage Removal

**Status:** Awaiting approval
**Sprint:** `workspace/2026-05-24-llm-dictionary-extraction/`
**Plan reference:** `IP01-llm-dictionary-extraction.md` Phase 1
**Decision references:** `DR01-deprecate-regex-dictionary.md`, `DR02-triage-then-llm-architecture.md`

## Scope of this phase

Delete the regex-based dictionary stage outright and strip all references from Python code, Make targets, tests, schemas, generated artifacts, agent/skill prose, and AGENTS notes. Leave the project in a clean state where there is no dictionary pipeline at all, so that Phase 2 (deterministic triage) can land on a blank slate.

## What was changed

### Deleted

- `src/frtb_align/dictionary/run.py`
- `src/frtb_align/dictionary/__main__.py`
- `src/frtb_align/dictionary/__pycache__/` (entire directory)
- `data/dictionary/terms.jsonl`
- `data/dictionary/index.json`
- `data/dictionary/` (now empty; will be re-created by Phase 2 triage)

### Code edits

- `src/frtb_align/common/schema.py` — removed `DictionaryTerm` model. Confirmed no other importers (Phase 2/3 will introduce `Candidate`, `CandidateEvidence`, new `DictionaryTerm`, `RejectedCandidate`, `TermsIndex`).
- `src/frtb_align/report/run.py` — `_dictionary_summary` now tolerates a missing `data/dictionary/` directory; HTML template reads `dictionary.status` instead of asserting term counts. Verified with `make report` (run `e986d7145f8a` succeeded; `reports/run_20260525T005744Z.html` written).
- `src/frtb_align/__init__.py` — docstring updated and `main()` help message points users to the forthcoming `make dictionary-triage` target.
- `Makefile` — removed `dictionary` target and its `.PHONY` entry, replaced with a comment recording the retirement and pointing to this sprint.
- `tests/test_pipeline_outputs.py` — dropped `test_generated_dictionary_outputs_validate` and removed the `DictionaryTerm` import.

### Doc / agent / skill edits

- `AGENTS.md` — four edits removing references to the regex dictionary stage; added a one-line note that the replacement is in progress in this sprint.
- `.opencode/agent/frtb-pipeline-orchestrator.md` — dictionary references stripped from the description, role summary, pipeline ordering, side-car review section, and reporting checklist. Replaced the former `Dictionary Review` section with a short pointer telling the orchestrator to hand off to the dedicated `frtb-dictionary-extractor` agent (to be authored in Phase 3).
- `.opencode/skills/frtb-ingestion-pipeline/SKILL.md` — equivalent treatment: description, pipeline ordering, division-of-labor block, Make command list, generated-artifacts list, schema list, and downstream-effect paragraph all updated; the entire `Dictionary Review` section replaced with a one-paragraph `Dictionary Extraction` handoff pointer.

### Intentionally **not** changed

- `config/pipeline.yaml` line 6 `dictionary_dir: data/dictionary` — kept. Phase 2 triage will reuse this path; deleting and re-adding the same line would only add diff noise.
- `src/frtb_align/dictionary/__init__.py` — kept as an empty package marker so Phase 2 has a clear home; verify in IR03 that no stale imports remain.

## Acceptance criteria check (IP01 Phase 1)

| Criterion | Status | Evidence |
|---|---|---|
| `src/frtb_align/dictionary/` regex implementation removed | Done | `run.py`, `__main__.py`, `__pycache__/` deleted; only empty `__init__.py` remains. |
| `make dictionary` target removed | Done | `Makefile` no longer contains a `dictionary` target or phony entry. |
| `DictionaryTerm` schema removed | Done | `schema.py` no longer defines or exports it; `test_pipeline_outputs.py` no longer imports it. |
| Generated `data/dictionary/*` cleared | Done | Both files deleted; directory empty. |
| Report tolerates missing dictionary outputs | Done | `make report` ran clean and produced `reports/run_20260525T005744Z.html`. |
| Orchestrator agent and pipeline skill no longer instruct dictionary review | Done | Both files now hand off to the forthcoming `frtb-dictionary-extractor` agent / `frtb-dictionary-extraction` skill (Phase 3). |
| `AGENTS.md` accurately reflects the new state | Done | Four edits applied; sprint pointer added. |

## Validation

- `make report` — passed (output above).
- `make lint` — **failed**, but the failures are pre-existing and unrelated to Phase 1. They originate in `.agents/skills/skill-creator/eval-viewer/generate_review.py` (vendored skill tooling: `I001`, `SIM105`, etc.). Confirmed by stashing all Phase 1 edits and rerunning `make lint`, which produced the identical failure set. **Recommended follow-up (out of sprint scope):** either add `.agents/skills/**` to `ruff`'s `exclude` list in `pyproject.toml` or fix the vendored file upstream. Flagging here rather than fixing because it is a separate concern from dictionary retirement.
- `make test` — **failed on one test**, also pre-existing and unrelated. `test_generated_enriched_outputs_validate` fails because `data/enriched/BCBS/cva.jsonl` (or a peer) contains rows that mix the deterministic `EnrichedNode` schema with semantic-enrichment side-car fields (`source_stage`, `agent_stage`, `cross_references`, `confidence`). Confirmed by stashing all Phase 1 edits and rerunning `make test`, which produced the identical failure. **Recommended follow-up (out of sprint scope):** track down which enrichment run wrote agent fields into the deterministic JSONL and either re-run `make enrich DOC=BCBS` to overwrite it or extend the test's skip list. Flagging here rather than fixing because it predates this sprint.

## Deviations from IP01

1. **`DictionaryTerm` removal pulled forward from Phase 2 to Phase 1.** IP01 originally scheduled the schema change for Phase 2 alongside new candidate models. After confirming no remaining importers, it was simpler to remove the obsolete class in the same commit set that removed the dictionary code. Phase 2 will *add* new schemas only, with no leftover deletions.
2. **Phase 0 (symlink install script) not yet executed.** IP01 sequenced Phase 0 → Phase 1, but Phase 1 had no dependency on the symlink helper, so it shipped first to keep the diff focused. Phase 0 will be folded into Phase 3 setup, when the dictionary skill is authored under `.agents/skills/frtb-dictionary-extraction/` and needs a symlink into `.opencode/skills/`. **DR02 Revisions still apply:** the new agent file at `.opencode/agent/frtb-dictionary-extractor.md` will be a regular file, not a symlink, because OpenCode does not hot-reload agent definitions.
3. **Pre-existing lint/test failures discovered.** Not caused by Phase 1, but flagged in Validation above so they do not silently block Phase 2.

## Proposed gate

Phase 1 acceptance criteria are met. Pre-existing `make lint` / `make test` failures are documented and isolated. Requesting approval to proceed to Phase 2 (deterministic triage implementation under `src/frtb_align/dictionary/triage.py`).
