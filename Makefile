DOC ?=

.PHONY: parse enrich align dictionary-triage report test lint install-opencode-links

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
