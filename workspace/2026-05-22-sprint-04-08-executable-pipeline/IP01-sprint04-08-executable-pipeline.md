# IP01 - Sprints 04-08 Executable Pipeline

## Scope

- Make `make enrich`, `make align`, `make dictionary`, and `make report` executable.
- Use deterministic local heuristics and cache metadata as a first pass so the whole pipeline can run without external LLM credentials.
- Preserve schema validation and version metadata so later LLM-backed implementations can replace heuristic internals without changing artifact surfaces.

## Acceptance

- `make enrich DOC=<doc>` succeeds for all parsed documents.
- `make align` emits BCBS-to-target alignment JSONL files.
- `make dictionary` emits `data/dictionary/terms.jsonl` and `index.json`.
- `make report` emits `reports/latest.html`.
- Generated artifacts validate through Pydantic schema tests.
- `make lint` and `make test` pass.

## Explicit Non-Goals

- Do not claim legal-equivalence quality for deterministic alignment labels.
- Do not integrate external LLM calls before credentials/model details are settled.
