DOC ?=
INGESTION_PROJECT := ingestion-pipeline/libs/frtb_align
UV_INGEST := uv run --project $(INGESTION_PROJECT)

.PHONY: parse enrich align build-units coverage-all align-eu-us2026 compare-eu-us2026 render-comparison dictionary-triage dictionary-extract dictionary-merge report test lint install-opencode-links validate-comparison

parse:
	$(UV_INGEST) python -m frtb_align.parse $(if $(DOC),--doc $(DOC),)

enrich:
	$(UV_INGEST) python -m frtb_align.enrich $(if $(DOC),--doc $(DOC),)

align:
	$(UV_INGEST) python -m frtb_align.align

# Build section-level alignment units from parsed market-risk data.
# Writes data/alignments/progressive/units/{EU,US_NPR_2026,...}.jsonl.
build-units:
	$(UV_INGEST) python -m frtb_align.align build-units $(if $(DOC),--doc $(DOC),)

# Run deterministic coverage validation on all 6 pairwise pairs.
# Writes data/alignments/progressive/coverage/*.coverage.json.
coverage-all:
	$(UV_INGEST) python -m frtb_align.align coverage-all

# Bidirectional EU <-> US_NPR_2026 market-risk lexical alignment.
# Produces data/alignments/EU_vs_US_NPR_2026.jsonl and the reverse.
# Used by the EU vs US NPR 2026 comparison sprint (workspace/2026-05-25-*).
align-eu-us2026:
	$(UV_INGEST) python -m frtb_align.align --anchor-doc EU --target-doc US_NPR_2026
	$(UV_INGEST) python -m frtb_align.align --anchor-doc US_NPR_2026 --target-doc EU

# `make dictionary` (regex stage) was retired in sprint
# 2026-05-24-llm-dictionary-extraction. `dictionary-triage` is its
# deterministic Stage A replacement. Stage B (`dictionary-extract`) is
# agent-driven and lives in the frtb-dictionary-extraction skill.
dictionary-triage:
	$(UV_INGEST) python -m frtb_align.dictionary $(if $(DOC),--doc $(DOC),)

# `dictionary-extract` (Stage B) is agent-driven through the ingestion
# orchestrator plus the frtb-dictionary-extraction supporting skill. This target
# validates any existing Stage B output and prints invocation guidance; it does
# not call an LLM from Python.
dictionary-extract:
	@echo "Stage B (dictionary extraction) is agent-driven."
	@echo "To run it, invoke the OpenCode agent: frtb-pipeline-orchestrator"
	@echo "  and ask it to use the frtb-dictionary-extraction skill for $(if $(DOC),$(DOC),each doc)."
	@echo
	@echo "Validating any existing Stage B output:"
	$(UV_INGEST) python ingestion-pipeline/libs/frtb_align/scripts/validate_dictionary_terms.py $(if $(DOC),--doc $(DOC),)

# Cross-doc merge (Phase 5): collapse per-doc terms.jsonl into a single
# cross_doc dictionary keyed by term_id. Deterministic, pure-Python.
dictionary-merge:
	$(UV_INGEST) python -m frtb_align.dictionary.merge

report:
	$(UV_INGEST) python -m frtb_align.report

# Orchestrate one iteration of the EU vs US NPR 2026 comparison run.
# Checks alignments + bundles, runs the validator, writes rewrite hints.
# Does NOT invoke the writer agent — operator hands off to it between runs.
# Exit 0 clean, 1 violations, 2 infrastructure / no cards (see compare.run).
compare-eu-us2026:
	$(UV_INGEST) python -m frtb_align.compare run --report eu_vs_us2026

# Render the EU vs US NPR 2026 comparison report from validated cards.
# Writes reports/eu_vs_us2026/{market_risk_comparison.md, .html,
# appendix_section_pairs.md}. Requires cards.jsonl to already be validated and
# the alignment files to be present (see `make align-eu-us2026`).
render-comparison:
	$(UV_INGEST) python -m frtb_align.compare render --report $(REPORT)

# Validate comparison cards under reports/<REPORT>/. Defaults to eu_vs_us2026.
# Reads reports/<REPORT>/cards.jsonl (or .in_progress/cards.jsonl) and writes
# cards.valid.jsonl, cards.failed.jsonl, report.json next to it. Exit 1 on
# violations, 2 on infrastructure errors. v1 grounding is sentence-recall (DR01).
REPORT ?= eu_vs_us2026
validate-comparison:
	$(UV_INGEST) python -m frtb_align.validate --report $(REPORT)

test:
	$(UV_INGEST) python -m pytest ingestion-pipeline/libs/frtb_align/tests

lint:
	$(UV_INGEST) python -m ruff check ingestion-pipeline query-layer
	$(UV_INGEST) python -m mypy ingestion-pipeline/libs/frtb_align/src/frtb_align/common ingestion-pipeline/libs/frtb_align/src/frtb_align/parse

# Idempotently link .opencode/skills/<name> -> .agents/skills/<name>.
# Agent files in .opencode/agent/ are authored directly (no symlinks).
# See workspace/2026-05-24-llm-dictionary-extraction/DR02 + DR03.
install-opencode-links:
	bash ingestion-pipeline/libs/frtb_align/scripts/install_opencode_links.sh
