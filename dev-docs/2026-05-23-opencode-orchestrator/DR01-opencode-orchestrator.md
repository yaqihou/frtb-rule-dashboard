# DR01: OpenCode Pipeline Orchestrator

## Context

The project now has an executable deterministic FRTB ingestion pipeline covering parse, enrich, align, dictionary, and report stages. The next workflow need is agent-assisted semantic review over generated candidates without replacing the Python pipeline.

## Decision

Create project-local OpenCode assets:

- `.opencode/skills/frtb-ingestion-pipeline/SKILL.md`
- `.opencode/agent/frtb-pipeline-orchestrator.md`

The skill documents the full deterministic pipeline, generated artifacts, expected counts, semantic alignment review rules, dictionary review rules, and validation expectations.

The agent acts as a subagent orchestrator. It runs or inspects `frtb_align` outputs first, then performs bounded semantic review over alignment and dictionary candidates.

## Trade-Offs

- The agent is configured with `edit: deny` and `bash: ask` to avoid accidental code/data writes by default. A primary agent can still create artifacts explicitly when the session permits it.
- Semantic review artifacts remain separate from deterministic outputs until a Python-owned refinement stage is implemented.
- No `opencode.json` was added, so the project does not override default agent/model behavior.

## Consequences

- Future sessions can ask for the `frtb-pipeline-orchestrator` subagent or trigger the `frtb-ingestion-pipeline` skill by mentioning the FRTB ingestion pipeline, semantic alignments, or dictionary refinement.
- OpenCode must be restarted before the newly added project-local agent and skill are available to the running application.
