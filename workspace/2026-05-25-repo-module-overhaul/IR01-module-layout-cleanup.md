# IR01 — Module Layout Cleanup

## Status

Completed.

## What Changed

Created the requested two-module repository structure:

```text
ingestion-pipeline/
  agents/
  skills/
  libs/

query-layer/
  agents/
  skills/
  libs/

data/
```

`data/` remains at the repository root as the shared intermediate layer.

## Moves

### Ingestion Pipeline

- `src/` → `ingestion-pipeline/libs/src/`
- `tests/` → `ingestion-pipeline/libs/tests/`
- `config/` → `ingestion-pipeline/libs/config/`
- `scripts/` → `ingestion-pipeline/libs/scripts/`
- `reference/` → `ingestion-pipeline/libs/reference/`
- `.opencode/agent/frtb-pipeline-orchestrator.md` →
  `ingestion-pipeline/agents/frtb-pipeline-orchestrator.md`
- `.opencode/agent/frtb-dictionary-extractor.md` →
  `ingestion-pipeline/agents/frtb-dictionary-extractor.md`
- `.opencode/skills/frtb-ingestion-pipeline` →
  `ingestion-pipeline/skills/frtb-ingestion-pipeline`
- `.agents/skills/frtb-dictionary-extraction` →
  `ingestion-pipeline/skills/frtb-dictionary-extraction`

### Query Layer

- `.opencode/agent/frtb-comparison-writer.md` →
  `query-layer/agents/frtb-comparison-writer.md`
- `.agents/skills/frtb-comparison-writer` →
  `query-layer/skills/frtb-comparison-writer`
- Added `query-layer/libs/` scaffold with `src/query_layer/__init__.py`.
- Corrected the scaffold to package-name-first layout:
  `query-layer/libs/query_layer/src/query_layer/`.

## Compatibility

- Root `Makefile` targets still work.
- `pyproject.toml` was later moved into `ingestion-pipeline/libs/`; the repo
  root is not a Python package.
- `.opencode/agent/*` and `.opencode/skills/*` are compatibility symlinks back
  to module-owned sources.
- `make install-opencode-links` now recreates those module symlinks.

## Path Updates

- Pipeline config now lives at `ingestion-pipeline/libs/config/pipeline.yaml`.
- Raw references now live under `ingestion-pipeline/libs/reference/`.
- Tests and snapshots now live under `ingestion-pipeline/libs/tests/`.
- Dictionary validator and manifest scripts now live under
  `ingestion-pipeline/libs/scripts/`.
- Root docs (`README.md`, `AGENTS.md`) now document the module split.

## Non-Changes

- No parser-quality fixes were attempted.
- No parse/enrich/alignment data was regenerated.
- `data/`, `reports/`, `workspace/`, and `dev-docs/` remain root-level.
- Historical sprint docs still contain old paths where they describe past work;
  only live module docs/skills/agents were updated.

## Validation

- `uv run --project ingestion-pipeline/libs python -c "import frtb_align; print(frtb_align.__file__)"` resolves
  to `ingestion-pipeline/libs/src/frtb_align/__init__.py`.
- `make lint` passed.
- `uv run pytest` passed: 98 tests.

## Deviation

`query-layer/libs/query_layer/src/query_layer` is intentionally only a scaffold and is not
used by runtime code yet. It has its own local `pyproject.toml`, but root Make
targets currently validate the ingestion project because that is the only active
Python package with tests.
