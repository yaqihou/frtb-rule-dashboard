# VR01: OpenCode Pipeline Orchestrator Validation

## Validation Performed

- Verified no existing project `opencode.json` or `.opencode` assets were present before the change.
- Added the skill at the expected project-local path: `.opencode/skills/frtb-ingestion-pipeline/SKILL.md`.
- Added the agent at the expected project-local path: `.opencode/agent/frtb-pipeline-orchestrator.md`.
- Read both files after creation to verify frontmatter and content.
- Confirmed only the new `.opencode` files are present under `.opencode/`.

## Python Validation

No Python tests were run because this change only adds OpenCode agent/skill documentation and does not modify `frtb_align` code or generated pipeline behavior.

## Known Limitation

The current OpenCode session will not hot-load the new assets. Restart OpenCode before using the new skill or subagent.
