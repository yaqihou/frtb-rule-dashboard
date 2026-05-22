DOC ?=

.PHONY: parse enrich align dictionary report test lint

parse:
	uv run python -m frtb_align.parse $(if $(DOC),--doc $(DOC),)

enrich:
	uv run python -m frtb_align.enrich $(if $(DOC),--doc $(DOC),)

align:
	uv run python -m frtb_align.align

dictionary:
	uv run python -m frtb_align.dictionary

report:
	uv run python -m frtb_align.report

test:
	uv run pytest

lint:
	uv run ruff check .
	uv run mypy src/frtb_align/common src/frtb_align/parse
