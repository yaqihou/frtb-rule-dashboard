DOC ?=

.PHONY: parse enrich align report test lint

parse:
	uv run python -m frtb_align.parse $(if $(DOC),--doc $(DOC),)

enrich:
	uv run python -m frtb_align.enrich $(if $(DOC),--doc $(DOC),)

align:
	uv run python -m frtb_align.align

# `make dictionary` (regex stage) was retired in sprint
# 2026-05-24-llm-dictionary-extraction. The replacement targets
# `dictionary-triage` (deterministic) and `dictionary-extract` (agent-driven)
# land in later phases of that sprint.

report:
	uv run python -m frtb_align.report

test:
	uv run pytest

lint:
	uv run ruff check .
	uv run mypy src/frtb_align/common src/frtb_align/parse
