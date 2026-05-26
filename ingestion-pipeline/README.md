# Ingestion Pipeline

Owns raw-source ingestion and deterministic intermediate data generation.

## Folders

- `agents/` — one OpenCode orchestrator agent for ingestion work.
- `skills/` — function-specific OpenCode skills used by the orchestrator.
- `libs/` — Python package, tests, config, scripts, and raw reference snapshots.

## Boundary

This module parses raw rule sources, enriches parsed nodes, performs alignment,
triages/extracts dictionary candidates, and writes deterministic reports.
It writes shared intermediate outputs under the repository-root `data/` folder.

It should not own user-facing dashboards or generated comparison reports; those
belong in `query-layer/`.
