DOC ?=

.PHONY: parse enrich align dictionary-triage dictionary-extract dictionary-merge report test lint install-opencode-links

parse:
	uv run python -m frtb_align.parse $(if $(DOC),--doc $(DOC),)

enrich:
	uv run python -m frtb_align.enrich $(if $(DOC),--doc $(DOC),)

align:
	uv run python -m frtb_align.align

# `make dictionary` (regex stage) was retired in sprint
# 2026-05-24-llm-dictionary-extraction. `dictionary-triage` is its
# deterministic Stage A replacement. Stage B (`dictionary-extract`) is
# agent-driven and lives in the frtb-dictionary-extraction skill.
dictionary-triage:
	uv run python -m frtb_align.dictionary $(if $(DOC),--doc $(DOC),)

# `dictionary-extract` (Stage B) is agent-driven. This target validates any
# existing Stage B output and prints the agent invocation instructions; it
# does not call an LLM from Python. See
# .agents/skills/frtb-dictionary-extraction/SKILL.md and
# .opencode/agent/frtb-dictionary-extractor.md.
dictionary-extract:
	@echo "Stage B (dictionary extraction) is agent-driven."
	@echo "To run it, invoke the OpenCode agent: frtb-dictionary-extractor"
	@echo "  e.g. ask the orchestrator to hand off to it for $(if $(DOC),$(DOC),each doc),"
	@echo "  or invoke the subagent directly per doc."
	@echo
	@echo "Validating any existing Stage B output:"
	uv run python scripts/validate_dictionary_terms.py $(if $(DOC),--doc $(DOC),)

# Cross-doc merge (Phase 5): collapse per-doc terms.jsonl into a single
# cross_doc dictionary keyed by term_id. Deterministic, pure-Python.
dictionary-merge:
	uv run python -m frtb_align.dictionary.merge

report:
	uv run python -m frtb_align.report

test:
	uv run pytest

lint:
	uv run ruff check .
	uv run mypy src/frtb_align/common src/frtb_align/parse

# Idempotently link .opencode/skills/<name> -> .agents/skills/<name>.
# Agent files in .opencode/agent/ are authored directly (no symlinks).
# See workspace/2026-05-24-llm-dictionary-extraction/DR02 + DR03.
install-opencode-links:
	bash scripts/install_opencode_links.sh
