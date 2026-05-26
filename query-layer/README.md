# Query Layer

Owns user-facing use of parsed/intermediate data.

## Folders

- `agents/` — OpenCode agents that author user-facing comparisons/reports.
- `skills/` — OpenCode skills for query/report generation tasks.
- `libs/` — future query APIs, dashboard generation, retrieval helpers, and
  presentation utilities.

## Boundary

This module consumes repository-root `data/` outputs produced by
`ingestion-pipeline/`. It should not parse raw legal sources or mutate the
ingestion pipeline's deterministic data contracts.
