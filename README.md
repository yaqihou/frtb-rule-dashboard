# FRTB Text Alignment Workspace

The repository is organized around two modules with a shared data layer.

## Modules

- `ingestion-pipeline/` — parse raw rules, enrich nodes, perform lexical text
  alignment, and write deterministic intermediate artifacts.
- `query-layer/` — consume generated data to build user-facing navigation,
  comparison, and reporting outputs.
- `data/` — shared intermediate layer between the two modules. The ingestion
  pipeline writes here; the query layer reads from here.

Each module is organized into:

- `agents/` — OpenCode agent definitions.
- `skills/` — OpenCode skills.
- `libs/` — executable code and supporting library assets.

## Current Python Package

The ingestion Python project owns its package metadata in:

```text
ingestion-pipeline/libs/frtb_align/pyproject.toml
```

The existing ingestion package remains named `frtb_align`, located at:

```text
ingestion-pipeline/libs/frtb_align/src/frtb_align/
```

Root Make targets continue to run it through `uv run --project ingestion-pipeline/libs/frtb_align`.

The query-layer libs scaffold follows the package-name-first convention:

```text
query-layer/libs/query_layer/src/query_layer/
query-layer/libs/query_layer/pyproject.toml
```

## Important Boundary

Parser-quality remediation should happen in `ingestion-pipeline/`. Dashboards,
query APIs, and generated user-facing reports should happen in `query-layer/`.
