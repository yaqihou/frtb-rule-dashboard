# IR03 — Agent/Skill Overhaul And Progressive Alignment Skill

## Status

Completed.

## What Changed

- Rewrote `ingestion-pipeline/agents/frtb-pipeline-orchestrator.md` so it owns
  general ingestion orchestration, function selection, deterministic commands,
  domain caveats, and escalation rules.
- Removed `ingestion-pipeline/skills/frtb-ingestion-pipeline/` because it was a
  duplicate orchestrator guide rather than a function-specific skill.
- Added `ingestion-pipeline/skills/frtb-progressive-alignment/SKILL.md` as a
  function-specific procedure for progressive LLM-powered alignment.
- Kept `ingestion-pipeline/skills/frtb-dictionary-extraction/SKILL.md` as the
  dictionary Stage B function procedure.
- Updated OpenCode symlink installer to expose only function-specific ingestion
  skills plus the single ingestion orchestrator.
- Updated query-layer agent/skill references so they point to the orchestrator
  rather than the removed broad ingestion skill or removed dictionary agent.

## Design Notes Captured

See `DR01-progressive-alignment-and-ingestion-agent-design.md` for:

- why current BCBS-anchor lexical alignment should be archived;
- why progressive coarse alignment is preferred;
- what deterministic validation can and cannot prove;
- why progressive alignment is a separate function-specific skill;
- parser-polish backlog note for EU `325ae` table extraction.

## Validation Plan

- Refresh `.opencode` symlinks with `make install-opencode-links`.
- Run `make lint`.
- Run `make test`.

## Non-Changes

- No parser data was regenerated.
- No legacy alignment files were archived yet.
- No progressive alignment Python/schema implementation was started.
