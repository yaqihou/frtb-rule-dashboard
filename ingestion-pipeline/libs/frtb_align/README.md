# Ingestion Pipeline Libs

This folder contains the deterministic Python package and its support assets.

## Contents

- `src/frtb_align/` — parser, enrichment, alignment, dictionary, validation,
  comparison bundling, and deterministic report code.
- `tests/` — tests and fixtures for the ingestion package.
- `config/` — pipeline configuration. Paths are written relative to the
  repository root unless otherwise noted.
- `reference/` — raw source snapshots used by parsers.
- `scripts/` — maintenance scripts for ingestion outputs and OpenCode shims.

## Shared Data Boundary

Generated outputs remain outside this module under root-level `data/`.
