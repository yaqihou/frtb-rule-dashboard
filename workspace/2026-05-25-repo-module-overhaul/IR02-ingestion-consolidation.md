# IR02 — Ingestion Agent/Skill and Libs Consolidation

## Status

Completed.

## What Changed

### Agent/Skill Model

The ingestion module now has one ingestion agent:

- `ingestion-pipeline/agents/frtb-pipeline-orchestrator.md`

Supporting skills live under `ingestion-pipeline/skills/`:

- `frtb-dictionary-extraction` — Stage B dictionary extraction procedure used
  by the orchestrator. It is a skill, not a separate agent.
- `frtb-progressive-alignment` — progressive LLM-powered alignment procedure
  used by the orchestrator. It is a skill, not a separate agent.

The old general `frtb-ingestion-pipeline` skill was removed because it duplicated
the orchestrator. Its durable pipeline/domain guidance now lives in the
orchestrator agent definition.

Removed the duplicate ingestion agent:

- `ingestion-pipeline/agents/frtb-dictionary-extractor.md`
- `.opencode/agent/frtb-dictionary-extractor.md` symlink

`make dictionary-extract` now points users to the orchestrator plus the
dictionary supporting skill, instead of a separate dictionary agent.

### Libs Layout

Nested the active ingestion Python project under a package-specific library
folder:

```text
ingestion-pipeline/libs/
  README.md
  frtb_align/
    pyproject.toml
    uv.lock
    src/frtb_align/
    tests/
    config/
    reference/
    scripts/
```

This leaves `ingestion-pipeline/libs/` ready for future sibling libraries.

## Compatibility Updates

- Root Make targets now use `uv run --project ingestion-pipeline/libs/frtb_align`.
- Pipeline config moved to `ingestion-pipeline/libs/frtb_align/config/pipeline.yaml`.
- Reference snapshots moved to `ingestion-pipeline/libs/frtb_align/reference/`.
- Scripts moved to `ingestion-pipeline/libs/frtb_align/scripts/`.
- Tests moved to `ingestion-pipeline/libs/frtb_align/tests/`.
- `.opencode/agent` now contains only:
  - `frtb-pipeline-orchestrator.md` (ingestion)
  - `frtb-comparison-writer.md` (query layer)
- `.opencode/skills` links to the module-owned skills.

## Validation

- `uv sync --project ingestion-pipeline/libs/frtb_align --frozen` passed.
- `make lint` passed.
- `make test` passed: 98 tests.
- Import check resolves `frtb_align` to
  `ingestion-pipeline/libs/frtb_align/src/frtb_align/__init__.py`.

## Notes

BCBS fixture snapshots were updated because `source.file` records now point to
the nested fixture path. No parser behavior or generated data was changed.
