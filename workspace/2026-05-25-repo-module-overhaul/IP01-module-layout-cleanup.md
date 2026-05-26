# IP01 — Module Layout Cleanup

## Goal

Reorganize the repository around two top-level modules and keep `data/` as the
intermediate layer between them.

## Target Layout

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
  parsed/
  enriched/
  alignments/
  dictionary/
  compare/
```

## Scope

- Move deterministic parser/enrichment/alignment/dictionary/report code under
  `ingestion-pipeline/libs/`.
- Move ingestion-oriented OpenCode agents/skills under
  `ingestion-pipeline/{agents,skills}/`.
- Move query/user-facing comparison assets under `query-layer/{agents,skills}/`.
- Add a query-layer libs scaffold for future dashboard/report consumers.
- Leave generated data in `data/`.
- Preserve OpenCode compatibility with `.opencode/` shims/symlinks.

## Non-Goals

- Do not fix parser quality yet.
- Do not regenerate parsed/enriched/alignment data.
- Do not rewrite the alignment algorithm.
- Do not delete historical reports or sprint records.

## Acceptance Criteria

- The repository has the requested module folders.
- Existing Python package imports still work through the new libs path.
- Make targets invoke the relocated code and scripts.
- OpenCode skill/agent source is organized under the modules, with `.opencode`
  retaining discoverable shims.
- `data/` remains at the repository root.
