# IP01 — EU vs US NPR 2026 Comparison + Traceability Validation

- Status: Proposed (awaiting Phase 1 approval)
- Sprint: `workspace/2026-05-25-eu-vs-us2026-comparison/`
- Companion: `DR01-comparison-and-validation-design.md`

## Phases

### Phase 1 — Layer A: EU ↔ US_NPR_2026 lexical alignment

Scope:

- Extend `src/frtb_align/align/run.py` (and `config/pipeline.yaml` if pairings are listed there) to add `EU → US_NPR_2026` and `US_NPR_2026 → EU` BM25 passes over market-risk scope.
- Output: `data/alignments/EU_vs_US_NPR_2026.jsonl` and `data/alignments/US_NPR_2026_vs_EU.jsonl`, schema identical to existing pairings (`method=align.lexical.v1`, top-k=5, includes `source_hashes`).
- Add `make align-eu-us2026` target.
- Update `align` tests to assert presence and schema of new files when generated.

Acceptance:

- `make align-eu-us2026` produces both files.
- Every row validates against the existing alignment Pydantic model.
- `make lint` and `make test` pass.
- IR01 lists row counts and a manual spot-check of 5 anchor pairs.

### Phase 2 — Card schema, taxonomy spine, and writer skill

Scope:

- Add `src/frtb_align/compare/` package with the Pydantic card schema from DR01, a topic-cluster registry (BCBS MAR spine + `misc-eu-only` / `misc-us-only` buckets), and an `assemble_context(cluster)` helper that joins Layer A rows + parsed text + enriched side-cars for a given cluster.
- Create OpenCode skill `frtb-comparison-writer` (and a thin agent under `.opencode/agent/`) that, given a cluster context bundle, emits one or more cards conforming to the schema. Skill mirrors `frtb-dictionary-extractor` pattern.
- Writer is iterated cluster-by-cluster; per-cluster output goes to `data/compare/eu_vs_us2026/cards/<cluster>.jsonl`. Final merged artifact: `reports/eu_vs_us2026/cards.jsonl`.

Acceptance:

- Schema lives in `src/frtb_align/compare/schema.py` with round-trip tests.
- Context bundles for all 15 clusters can be produced deterministically by `uv run python -m frtb_align.compare.context --cluster <id>`.
- Skill markdown + agent committed under `.agents/skills/` and `.opencode/agent/`, with `make install-opencode-links` updated if needed.
- IR02 documents at least one example cluster (`SBM-Delta`) walked end-to-end manually.

### Phase 3 — Layer C: traceability validator

Scope:

- New stage `src/frtb_align/validate/run.py` implementing the four validation rules from DR01 (anchor existence, verbatim quote, sentence grounding via Jaccard + embedding, coverage symmetry).
- Add `sentence-transformers` as an optional extra `[validate]` in `pyproject.toml`; validator fails closed with a clear error if missing.
- Add `make validate-comparison REPORT=eu_vs_us2026` target.
- Output: `reports/<report>/validation_report.json` and `cards.failed.jsonl`. Exit codes per DR01.
- Unit tests with synthetic cards covering each violation code (`stale_anchor`, `unverified_quote`, `unsupported_claim`, `missing_absence_evidence`) and a happy-path card.

Acceptance:

- Validator runs in <60s on a 50-card report on a developer laptop (embedding cached).
- Each violation type is exercised by a unit test.
- IR03 includes a sample `validation_report.json`.

### Phase 4 — Regeneration loop + Make orchestration

Scope:

- Driver script `scripts/compare_eu_us2026.py` (or `src/frtb_align/compare/run.py`) that: (a) ensures Layer A is fresh, (b) calls the writer agent cluster-by-cluster, (c) runs validator, (d) on failures iterates writer on failed cards only up to N=3 times.
- Make targets: `make align-eu-us2026`, `make compare-eu-us2026`, `make validate-comparison`.
- Driver writes a per-run audit log under `reports/eu_vs_us2026/run_<timestamp>.log` listing iterations, violation counts per round, and final pass/fail.

Acceptance:

- A dry-run with a stubbed writer (deterministic, returns a known-good card) completes cleanly under `pytest`.
- A real run on at least 3 clusters produces a passing report; IR04 captures the iteration counts.

### Phase 5 — Report rendering + retrospective

Scope:

- Extend `src/frtb_align/report/run.py` (or a new `compare/render.py`) to emit:
  - `reports/eu_vs_us2026/market_risk_comparison.md` — topic-cluster cards with inline anchor links.
  - `reports/eu_vs_us2026/appendix_section_pairs.md` — section-by-section pairing table sourced from Layer A.
  - `reports/eu_vs_us2026/market_risk_comparison.html` rendered from the Markdown.
- Calibrate embedding threshold against a 10-card gold set, record the result in VR01.
- VR01 (validation record): final validator output, gold-set calibration, known limitations.
- RR01 (retrospective): outcomes, deviations, follow-ups (e.g. promoting validator to a generic `compare` stage for BCBS↔others).

Acceptance:

- `reports/eu_vs_us2026/market_risk_comparison.{md,html}` exist, validator green.
- VR01 + RR01 written; sprint folder moved to `dev-docs/`.

## Phase gates

After each phase, an IR is written and approval is requested before the next phase begins. Deviations from this IP are logged in the IR at the time they occur.

## Out of scope

- LLM-driven semantic alignment (Layer A stays lexical for v1; cards may surface where lexical retrieval missed and flag for follow-up).
- CVA, commentary, and other scopes — market-risk only this sprint.
- Cross-doc rollups to BCBS (already covered by existing alignments + dictionary work).
