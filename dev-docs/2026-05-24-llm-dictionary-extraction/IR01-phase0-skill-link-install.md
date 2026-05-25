# IR01 — Phase 0: Repo hygiene and skill-link install

**Status:** Awaiting approval
**Sprint:** `workspace/2026-05-24-llm-dictionary-extraction/`
**Plan reference:** `IP01-llm-dictionary-extraction.md` Phase 0
**Decision references:** `DR02-triage-then-llm-architecture.md`, `DR03-per-doc-dictionary-layout.md`

## Scope of this phase

Set up the symlink convention for OpenCode skills before Phase 3 authors a new skill. Per DR02 Revisions, skills are authored under `.agents/skills/<name>/` (canonical source) and linked into `.opencode/skills/<name>` via symlink; agent files stay regular files under `.opencode/agent/`.

This phase landed after Phase 1 and Phase 2 (not before, as IP01 originally sequenced it) because Phase 1's regex removal had no dependency on the symlink convention and Phase 2's triage stage is pure Python with no OpenCode skill at all. Logged here rather than deferred to the retrospective.

## What was changed

- `scripts/install_opencode_links.sh` — bash script that idempotently creates `.opencode/skills/<name>` symlinks pointing at `../../.agents/skills/<name>`. Safe to re-run: leaves existing correct symlinks alone, replaces wrong ones, and refuses to clobber non-symlink directories (so the pre-existing real `frtb-ingestion-pipeline` skill dir is untouched). Logs `ok`/`fix`/`new`/`skip` per link to stderr.
- `Makefile` — added `install-opencode-links` target and `.PHONY` entry; comment explains the convention.
- `AGENTS.md` — added "Install OpenCode skill symlinks" to the Commands section.
- The link list currently contains only `frtb-dictionary-extraction`. The source directory `.agents/skills/frtb-dictionary-extraction/` does not exist yet (Phase 3 creates it); the script logs `skip` for missing sources, which is the intended behavior for an empty-source pre-Phase-3 run.

## Intentionally **not** changed

- `.opencode/skills/frtb-ingestion-pipeline/` remains a real directory rather than a symlink. Migrating it to the new convention is out of scope for this sprint; doing so requires moving the source into `.agents/skills/`, which is a separate hygiene change that should not be bundled into the dictionary sprint.
- `.opencode/agent/frtb-pipeline-orchestrator.md` and any other agent files are unaffected. Agents stay as regular files.

## Verification

- `bash scripts/install_opencode_links.sh` on the current tree prints `skip .opencode/skills/frtb-dictionary-extraction: source .agents/skills/frtb-dictionary-extraction does not exist yet` and exits 0.
- `make install-opencode-links` invokes the script with the same result.
- After Phase 3 creates `.agents/skills/frtb-dictionary-extraction/SKILL.md`, re-running the target will print `new .opencode/skills/frtb-dictionary-extraction -> ../../.agents/skills/frtb-dictionary-extraction`. A subsequent run will print `ok`.
- `make lint` and `make test` continue to pass (no changes to Python sources in this phase).

## Files touched

```
AGENTS.md
Makefile
scripts/install_opencode_links.sh   (new)
```

## Ready for approval

If approved, Phase 3 begins next: author term schemas + validator script, author the skill (which will activate the symlink), and author the agent file.
