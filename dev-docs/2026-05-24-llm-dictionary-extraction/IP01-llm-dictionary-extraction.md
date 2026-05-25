# IP01 — LLM-powered dictionary extraction

- Status: Proposed (awaiting approval before Phase 1)
- Date: 2026-05-24
- Sprint: 2026-05-24-llm-dictionary-extraction
- Decisions: DR01 (deprecate regex), DR02 (triage + LLM)

## Scope

Replace the regex-based dictionary stage with a two-stage pipeline: a deterministic Python triage that produces `candidates.jsonl` with surrounding context, and an OpenCode agent + skill that validates, normalizes, and synthesises definitions into `terms.jsonl`. Cover BCBS, US_NPR_2023, US_NPR_2026, and EU.

## Out of scope

- Refactoring the enrich stage's definition extractor (separate sprint).
- Backfilling the alignment stage to consume the new dictionary (follow-up).
- Any LLM-based change to the parse or align stages.

## Phases and acceptance criteria

Each phase ends with an IR checkpoint and waits for approval before the next begins.

---

### Phase 0 — Repo hygiene and link install (no behaviour change)

**Work**

- Add `scripts/install_opencode_links.sh` (or a Make target `make install-opencode-links`) that creates the skill symlink specified in DR02:
  - `.opencode/skills/frtb-dictionary-extraction -> ../../.agents/skills/frtb-dictionary-extraction`
- The agent file is authored directly under `.opencode/agent/frtb-dictionary-extractor.md` (no symlink — see DR02 Revisions). The install script does not touch agent files.
- Update `AGENTS.md` with a short note on the split convention: skill source under `.agents/skills/` symlinked into `.opencode/skills/`; agent files authored directly in `.opencode/agent/`.
- Verify the existing `frtb-ingestion-pipeline` and `frtb-pipeline-orchestrator` paths are not affected.

**Acceptance criteria**

- Running the install script on a clean checkout creates the skill symlink idempotently.
- `make lint` passes.
- No changes to `data/` or pipeline outputs.

**IR01** documents the script and the AGENTS.md update.

---

### Phase 1 — Remove the regex dictionary stage (per DR01)

**Work**

- Delete `src/frtb_align/dictionary/run.py`.
- Remove the `dictionary` Click command registration from `pyproject.toml`.
- Remove the `make dictionary` target.
- Delete `data/dictionary/terms.jsonl` and `data/dictionary/index.json`.
- Remove `DictionaryTerm` from `src/frtb_align/common/schema.py` only if no other module imports it after this commit; otherwise mark deprecated and remove in Phase 2.
- Update `src/frtb_align/report/run.py` to tolerate the absence of `data/dictionary/*.jsonl` (drop the section or print "pending").
- Update or remove any tests asserting on dictionary output existence.
- Update `AGENTS.md` "Source Layout" and "Commands" sections to remove the obsolete stage references.

**Acceptance criteria**

- `make lint` and `make test` pass.
- `make report` runs and produces an HTML report without dictionary content.
- `git grep -i dictionary` returns only references to the new triage stage planned for Phase 2 (or none yet).

**IR02** documents removals, any unexpected import dependencies, and test updates.

---

### Phase 2 — Stage A: deterministic triage module

**Work**

- Add `src/frtb_align/dictionary/triage.py` implementing the candidate-generation algorithm in DR02 (acronyms with inline-expansion pairing, defined terms, enrichment keywords, filtered noun phrases, evidence floor, context windows, deterministic ordering, atomic write).
- Add Pydantic models for `Candidate`, `CandidateEvidence`, and the candidates index to `src/frtb_align/common/schema.py`.
- Add CLI entry point `frtb-align-dictionary-triage` (or equivalent) registered in `pyproject.toml`.
- Add `make dictionary-triage` Make target.
- Update `config/pipeline.yaml` if a new path or parameter is needed (e.g., `dictionary_dir`, evidence floor thresholds).
- Add unit tests under `tests/test_dictionary_triage.py`:
  - Acronym extraction with both inline-expansion patterns
  - Function-word filter (positive + negative cases per candidate type)
  - Evidence floor application
  - Context window clipping at sentence boundaries
  - Deterministic ordering and stable `candidate_id` hashing across runs
  - Skipping of `semantic_enrichment.jsonl`
- Add a snapshot test over a small fixture set covering BCBS + US_NPR_2026 + EU enriched samples.
- Update `AGENTS.md` "Commands" and "Source Layout".

**Acceptance criteria**

- `make dictionary-triage` on the current `data/enriched/` corpus produces `candidates.jsonl` with row count materially lower than the old 5,043 (target: < 1,500 candidates after the evidence floor; report actual in IR03).
- Acronyms `AACL`, `ABCP`, `ACTP`, `RTPL`, `HPL` appear with paired expansions where evidence exists.
- No candidate has a leading or trailing stopword in its `surface`.
- All new unit tests pass; snapshots are stable across two consecutive runs.
- `make lint` strict mypy on `src/frtb_align/common` and `src/frtb_align/dictionary` is clean.

**IR03** reports candidate counts per doc, per `candidate_type`, evidence-floor drop counts, and any surprises in the corpus.

---

### Phase 3 — Stage B: agent + skill

**Work**

- Author `.opencode/agent/frtb-dictionary-extractor.md` directly (no symlink; OpenCode does not hot-reload agents). Describes purpose, allowed tools, output contract.
- Author `.agents/skills/frtb-dictionary-extraction/SKILL.md` (procedure: batch sizing, evidence-citation rule, merge-by-concept rule, append-only write protocol, schema validation, `terms.jsonl` and `rejected.jsonl` atomic write, `terms_index.json` with `stage_version=dictionary.llm.v1` and run metadata).
- Run the Phase 0 install script to create the skill symlink at `.opencode/skills/frtb-dictionary-extraction`.
- Add Pydantic models for `DictionaryTerm` (new schema), `RejectedCandidate`, and `TermsIndex` to `src/frtb_align/common/schema.py`.
- Add a Python validator script (`scripts/validate_dictionary_terms.py`) the agent can invoke to confirm its output passes schema validation before atomically writing the final file.
- Add `make dictionary-extract` as a documented agent-driven target that prints the invocation instructions and runs the validator on existing output.
- Document the end-to-end workflow in `.agents/skills/frtb-dictionary-extraction/SKILL.md` and link it from `AGENTS.md`.

**Acceptance criteria**

- The skill, when followed by the agent over a small candidate sample (e.g., 20 candidates spanning all four candidate types), produces a `terms.jsonl` that:
  - Validates against the Pydantic schema.
  - Has every term row carrying at least one `source_quote` taken verbatim from the corresponding candidate's `evidence`.
  - Merges acronym + expansion candidates that refer to the same concept under one `term_id`.
- The validator script exits non-zero on any malformed row.
- `rejected.jsonl` accounts for every input candidate that does not appear in `terms.jsonl` (no silent drops).

**IR04** documents the sample run, batch sizes used, validator results, and any prompt or contract adjustments made during the dry run.

---

### Phase 4 — Full corpus extraction (agent-driven)

**Work**

- Run the agent over the full `candidates.jsonl` from Phase 2.
- Spot-check a stratified sample of ~30 term rows across all four docs and all categories.
- Update `make report` to surface dictionary metrics (term count, cross-doc term count, needs_review count).

**Acceptance criteria**

- `terms.jsonl` exists, validates, and is non-empty for each doc.
- Spot-check finds no row that lacks a verbatim source quote.
- Cross-doc term count (`len(docs) >= 2`) is reported and is plausibly the high-value subset for alignment work.
- HTML report renders the new dictionary section.

**IR05** documents the run, spot-check results, and any candidates flagged for triage refinement in a follow-up.

---

### Phase 5 — Validation and retrospective

**Work**

- VR01: validation record covering test results, edge cases (e.g., EU `Article.325*` acronym density), known limitations, reproducibility notes.
- RR01: retrospective covering what changed vs the plan, lessons learned, and suggested follow-ups (most likely: enrich-stage definition extractor refinement, alignment stage consuming the new dictionary).
- Move sprint folder from `workspace/` to `dev-docs/`.

**Acceptance criteria**

- VR01 and RR01 written.
- Sprint folder relocated.
- No open in-progress todos.

---

## Phase gate protocol

- Each phase ends with an IR. The agent does not proceed to the next phase without explicit approval.
- Any deviation from this plan is logged in the relevant IR at the time it occurs, not deferred to the retrospective.
- If a phase reveals a flaw in DR02 (e.g., the evidence floor is too aggressive), the DR is updated in place with a "Revisions" section and the IR cross-references the change.

## Risks and mitigations

| Risk | Mitigation |
|---|---|
| Phase 2 candidate count is still too high to be agent-tractable. | Adjust the evidence floor before Phase 3; document in IR03. |
| Phase 2 drops a candidate that the LLM would have rescued (false negative). | `candidates_dropped.jsonl` is preserved so we can audit; a follow-up can lower the floor for selected `candidate_type`s. |
| Agent merge-by-concept produces over-aggressive collapses (e.g., distinct US vs EU concepts merged). | The `needs_review` flag and `source_quotes` from multiple docs make this auditable; spot-check covers this in Phase 4. |
| Symlink approach breaks on Windows. | The repo is macOS/Linux only per existing tooling; document the assumption in `AGENTS.md`. |
