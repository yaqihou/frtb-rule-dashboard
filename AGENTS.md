# Agent Notes

## Project State
- This repo is split into two top-level modules plus shared `data/`:
  `ingestion-pipeline/` owns parsing/enrichment/alignment, and `query-layer/`
  owns user-facing querying/reporting over generated data.
- The repo root is an all-in-one workspace, not a Python package. The ingestion
  Python project lives under `ingestion-pipeline/libs/frtb_align/` and the
  package source lives under `ingestion-pipeline/libs/frtb_align/src/frtb_align`.
  Run ingestion Python, tests, lint, and scripts through Make targets or
  `uv run --project ingestion-pipeline/libs/frtb_align ...`.
- Query-layer Python scaffold lives under `query-layer/libs/query_layer/` with
  package-name-first layout: `query_layer/src/query_layer`.
- Current implemented pipeline stages are parse, enrich, align, dictionary-triage (Stage A), and report. The legacy regex dictionary stage was retired in sprint `workspace/2026-05-24-llm-dictionary-extraction/`; Stage B (LLM term extraction) is agent-driven and still in progress.
- `make parse DOC=BCBS` writes `data/parsed/BCBS/{market-risk,cva,other}.jsonl` and `index.json`.
- `make parse DOC=US_NPR_2023` writes `data/parsed/US_NPR_2023/{market-risk,cva,other,commentary}.jsonl` and `index.json`.
- `make parse DOC=EU` writes `data/parsed/EU/market-risk.jsonl` and `index.json`.
- `make parse DOC=US_NPR_2026` writes `data/parsed/US_NPR_2026/{market-risk,cva,other,commentary}.jsonl` and `index.json`.
- `make enrich DOC=<doc>` writes deterministic lexical enrichments under `data/enriched/<doc>/`. No LLM is called; the stage is pure-Python.
- `make align` writes lexical BM25 alignments from BCBS market-risk anchors to US NPR 2023, EU, and US NPR 2026 under `data/alignments/`.
- `make report` writes an HTML run report to `reports/run_<timestamp>.html` and `reports/latest.html`.

## Commands
- Install/sync ingestion project exactly like CI: `uv sync --project ingestion-pipeline/libs/frtb_align --frozen`.
- Parse BCBS: `make parse DOC=BCBS`.
- Parse US NPR 2023: `make parse DOC=US_NPR_2023`.
- Parse EU CRR: `make parse DOC=EU`.
- Parse US NPR 2026: `make parse DOC=US_NPR_2026`.
- Enrich one parsed doc: `make enrich DOC=BCBS` or another doc ID.
- Run all alignments: `make align`.
- Build HTML report: `make report`.
- Run dictionary triage (Stage A): `make dictionary-triage` (optionally `DOC=BCBS`).
- Validate Stage B dictionary output: `make dictionary-extract` (validator + agent invocation hint; with no `DOC=`, missing per-doc output is reported as `pending` and is not an error).
- Merge per-doc dictionaries into cross-doc index: `make dictionary-merge` (writes `data/dictionary/cross_doc/{terms.jsonl,terms_index.json}`).
- Install OpenCode compatibility symlinks: `make install-opencode-links`
  (idempotent; links `.opencode/skills` and `.opencode/agent` back to module
  sources under `ingestion-pipeline/` and `query-layer/`).
- Run all tests: `make test`.
- Run a focused test: `uv run --project ingestion-pipeline/libs/frtb_align pytest ingestion-pipeline/libs/frtb_align/tests/test_bcbs_parser.py -k <name>`.
- Update parser snapshots intentionally: `uv run --project ingestion-pipeline/libs/frtb_align pytest ingestion-pipeline/libs/frtb_align/tests --snapshot-update`; this command reports snapshot writes as errors, then rerun `make test` to verify.
- Lint/typecheck: `make lint` runs `ruff check .` then strict mypy on
  `ingestion-pipeline/libs/frtb_align/src/frtb_align/common` and
  `ingestion-pipeline/libs/frtb_align/src/frtb_align/parse`.
- Rebuild source manifest after reference-file changes:
  `uv run --project ingestion-pipeline/libs/frtb_align python ingestion-pipeline/libs/frtb_align/scripts/snapshot_manifest.py`.

## Source Layout
- `ingestion-pipeline/libs/frtb_align/config/pipeline.yaml` is the source for input/output paths, BCBS URL snapshot params (`published=20200327`, `inforce=20230101`), and Federal Register URL params.
- `ingestion-pipeline/libs/frtb_align/src/frtb_align/parse/run.py` dispatches parse CLIs; active adapters are `parse/adapters/bcbs.py`, `parse/adapters/fedreg.py`, and `parse/adapters/eurlex.py`.
- `ingestion-pipeline/libs/frtb_align/src/frtb_align/enrich/run.py` is deterministic, pure-Python lexical enrichment. It does NOT call an LLM, load a prompt, or maintain a model cache. LLM-powered semantic enrichment lives in the OpenCode agent harness (`.opencode/agent/frtb-pipeline-orchestrator.md`) and writes side-car JSONL under `data/enriched/<doc>/semantic_enrichment.jsonl`.
- Ingestion has one orchestrator agent. Supporting skills are function-specific: `frtb-dictionary-extraction` and `frtb-progressive-alignment`.
- `ingestion-pipeline/libs/frtb_align/src/frtb_align/align/run.py` uses BM25 lexical retrieval over enriched market-risk nodes; it is a first-pass alignment surface, not a reviewed legal equivalence classifier.
- `ingestion-pipeline/libs/frtb_align/src/frtb_align/report/run.py` summarizes generated outputs into HTML.
- `ingestion-pipeline/libs/frtb_align/src/frtb_align/common/schema.py` defines the JSONL contract; generated parsed outputs should validate through these Pydantic models.
- BCBS parser fixtures live in `ingestion-pipeline/libs/frtb_align/tests/fixtures/bcbs/`; snapshots live under `ingestion-pipeline/libs/frtb_align/tests/snapshots/test_bcbs_parser/`.

## Repo-Specific Gotchas
- The audited BCBS file has 654 top-level nodes total, but `market-risk.jsonl` has 457 because MAR40, MAR50, and MAR90 are routed to deferred `other`/`cva` scopes; do not “fix” this count without changing scope policy.
- Saved BCBS formulas are mostly SVG image markup with `bcbsformula` classes, not real MathML; the parser preserves raw formula HTML while using `format="mathml"` for the current schema contract.
- Full BCBS footnote bodies are not embedded in the saved source HTML; full-run footnotes may have `text=null` while fixture tests cover resolvable footnotes.
- US NPR 2023 has no rendered HTML bundle on disk; FedReg formulas are `GPH/GID` placeholders with `format="image"` and `image_path=null`.
- US NPR 2023 common-rule Subpart F market-risk scope is `§__.201` through `§__.217`; `§__.220` through `§__.225` are deferred CVA.
- US NPR 2026 uses a flat Federal Register common-rule layout; Subpart F sections are reconstructed from headings under `SUPLINF`, not direct `SECTION` children.
- US NPR 2026 formula images resolve from XML `GID` values to `ingestion-pipeline/libs/frtb_align/reference/US-NPR-2026/US-NPR-2026_files/*_original_size.png` via the saved HTML bundle.
- US NPR 2026 source contains AMDPAR text `Revision the definition...`; treat this as the `revise` verb typo, not an unsupported instruction.
- EU CRR parsing is limited to present in-scope Article 325* and numeric Article 326-377 IDs from `ingestion-pipeline/libs/frtb_align/reference/EU-Rule-575-2013.html`; this source currently contains 325* and 326-361, then jumps to Article 378.
- Enrichment, alignment, and dictionary outputs are deterministic first passes; treat relation labels and terms as machine-generated candidates until reviewed or upgraded with LLM classifiers/gold sets.
- `data/parsed/BCBS/` is generated but currently used by `tests/test_bcbs_outputs.py` when present; rerun `make parse DOC=BCBS` before relying on that validation.
- Generated parse/enrich/alignment outputs are validated by tests when present; rerun the relevant Make target before relying on that validation. Dictionary outputs are between regimes during sprint `2026-05-24-llm-dictionary-extraction/`.
- Sprint records and implementation plan live under `workspace/`; follow the phase-gate convention before starting the next sprint.
