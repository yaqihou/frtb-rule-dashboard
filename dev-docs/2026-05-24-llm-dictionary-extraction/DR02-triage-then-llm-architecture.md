# DR02 — Triage + LLM architecture for dictionary extraction

- Status: Accepted
- Date: 2026-05-24
- Sprint: 2026-05-24-llm-dictionary-extraction
- Supersedes: the regex stage retired in DR01

## Context

After retiring the regex stage (DR01), we need a dictionary extraction pipeline that produces a small, reviewable, high-precision glossary of FRTB terms across BCBS, US_NPR_2023, US_NPR_2026, and EU sources. The artifact must be useful as a cross-document alignment aid, not as a bag-of-phrases.

Two requirements shape the architecture:

1. **Triage before LLM.** Sending raw rule prose to an LLM is wasteful and non-deterministic. A deterministic Python pre-filter should narrow the search space to candidate spans with surrounding context. The LLM's job is validation, normalization, and definition synthesis — not candidate discovery.
2. **Reproducible from CI for the deterministic half; agent-driven for the LLM half.** This mirrors the existing pattern where `make enrich` is pure Python and `data/enriched/<doc>/semantic_enrichment.jsonl` is written by the OpenCode agent harness (`frtb-pipeline-orchestrator` + `frtb-ingestion-pipeline` skill).

## Options considered

### Stage B (LLM) execution model

| Option | Pros | Cons |
|---|---|---|
| **A. OpenCode agent + skill, side-car JSONL output** | Consistent with the existing semantic-enrichment pattern; no new runtime dependency in `frtb_align`; the package stays CI-runnable without API keys; reviewable transcripts. | Requires running the agent locally to refresh terms; cannot be part of `make test`. |
| B. Direct LLM SDK call inside `src/frtb_align/dictionary/extract.py` | Single `make` target end-to-end; fully scriptable. | Adds an SDK and API-key surface to the package; conflicts with the established side-car convention; complicates CI. |
| C. Defer Stage B; ship Stage A first | Smaller initial sprint. | Postpones the question that motivated the work; the user explicitly asked for LLM-powered validation. |

### Skill/agent source location

The user requested that new skill and agent files live under a root folder and be symlinked into `.opencode/` rather than authored directly inside `.opencode/`. The repo already has `.agents/skills/skill-creator/` at root, indicating the convention is in flight.

A follow-up clarification: **OpenCode does not hot-reload agent definitions** — editing the agent markdown requires an OpenCode restart for changes to take effect. This makes symlinking the agent file an indirection with no operational benefit (we restart either way). Skills, by contrast, are re-read on tool load, so symlinking the skill directory is harmless and preserves the `.agents/`-as-source-of-truth convention.

| Option | Pros | Cons |
|---|---|---|
| **A (split). Skill: `.agents/skills/<name>/` symlinked into `.opencode/skills/`. Agent: authored directly under `.opencode/agent/<name>.md`** | Matches the `.agents/skills/skill-creator/` precedent for the larger artifact; avoids pointless symlink indirection for the file that requires a restart anyway. | Two conventions to document. |
| B. Both under `.agents/`, both symlinked | Single convention. | Symlinking the agent file buys nothing given the hot-reload constraint. |
| C. Author directly under `.opencode/` for both (current `frtb-ingestion-pipeline` pattern) | Zero indirection. | Conflicts with the user's stated preference for the skill source location. |

## Decision

**Stage B: Option A** — OpenCode agent + skill, side-car JSONL output.

**Skill/agent location: Option A (split)** — skill source under `.agents/skills/<name>/` symlinked into `.opencode/skills/`; agent file authored directly under `.opencode/agent/<name>.md` (no symlink, since OpenCode requires restart on agent changes).

### Concrete component layout

```
src/frtb_align/dictionary/
  triage.py                # Stage A: deterministic candidate generation
  __init__.py              # CLI exports (replaces run.py)
.agents/
  skills/
    frtb-dictionary-extraction/
      SKILL.md             # Stage B procedure for the agent
.opencode/
  skills/
    frtb-dictionary-extraction -> ../../.agents/skills/frtb-dictionary-extraction
  agent/
    frtb-dictionary-extractor.md   # authored here directly (no symlink)
data/dictionary/
  candidates.jsonl         # Stage A output
  candidates_index.json
  terms.jsonl              # Stage B output (agent-written)
  rejected.jsonl           # Stage B audit trail
  terms_index.json
```

### Stage A — `dictionary/triage` (deterministic, CI-runnable)

**Input:** `data/enriched/<doc>/*.jsonl` for each in {BCBS, US_NPR_2023, US_NPR_2026, EU}. Skip `semantic_enrichment.jsonl` (different schema, same rule as the current pipeline).

**Candidate sources, in priority order:**

1. **Acronyms.** Token-level match of `[A-Z]{2,6}` against `text_summary`, `heading`, and `definitions`. Inline expansion pairing via two patterns:
   - `<Capitalized Phrase> (ACRONYM)`
   - `ACRONYM (<expansion phrase>)`
   When matched, the acronym and expansion are emitted as one candidate with `candidate_type=acronym` and `proposed_expansion` set.
2. **Defined-term capture.** Every non-empty `EnrichedNode.definitions` entry becomes a candidate with `candidate_type=defined_term`.
3. **Enrichment keywords.** `EnrichedNode.keywords` aggregated across nodes, frequency-ranked, deduped against (1) and (2). Candidate type `keyword`.
4. **Noun-phrase fragments** from `text_summary` only (not `heading`), filtered by:
   - 2–5 tokens
   - no token in a function-word set (`the of a an and or to for in on by as is are be been have has had that this these those with from at not shall may will can do does did such where when which if so also only more less than then no all any each other same some but however accordingly additionally finally`)
   - does not start or end with a stopword
   - Candidate type `noun_phrase`.

**Evidence floor (applied after deduplication):** keep candidate iff any of:

- `candidate_type in {acronym, defined_term}`, or
- `len(docs) >= 2` (cross-doc), or
- `occurrence_count >= 3` across distinct `node_ids` within a single doc

Candidates that fail the floor are written to `data/dictionary/candidates_dropped.jsonl` for audit and never reach the LLM.

**Candidate record schema (`candidates.jsonl`):**

```json
{
  "candidate_id": "<sha256:16>",
  "surface": "across bucket aggregation",
  "candidate_type": "acronym|defined_term|keyword|noun_phrase",
  "proposed_expansion": null,
  "docs": ["US_NPR_2023", "US_NPR_2026"],
  "occurrence_count": 15,
  "evidence": [
    {"doc": "US_NPR_2023", "node_id": "US_NPR_2023:§__.206:p22", "context_before": "...", "context_match": "...", "context_after": "..."}
  ],
  "evidence_truncated": false,
  "hash": "sha256:..."
}
```

Context window: ±200 characters around the match, clipped to sentence boundaries when feasible. Cap at 5 evidence rows per candidate (deterministically sampled across docs); set `evidence_truncated=true` if more exist.

**Stage version:** `dictionary.triage.v1`.

### Stage B — `frtb-dictionary-extraction` skill (LLM, agent-driven)

The skill defines the procedure the agent follows. The agent (`frtb-dictionary-extractor`) reads `candidates.jsonl` in deterministic, hashable batches and emits two side-car files written atomically:

- `data/dictionary/terms.jsonl` — accepted terms
- `data/dictionary/rejected.jsonl` — explicitly rejected candidates with reason

**Term record schema (`terms.jsonl`):**

```json
{
  "term_id": "<sha256:16 of canonical_term>",
  "canonical_term": "Adjusted Allowances for Credit Losses",
  "aliases": ["AACL"],
  "definition": "<concise; sourced from evidence>",
  "category": "metric|methodology|legal_entity|risk_factor|risk_class|instrument|regulatory_construct",
  "docs": ["US_NPR_2023", "US_NPR_2026"],
  "source_candidate_ids": ["..."],
  "source_quotes": [
    {"doc": "US_NPR_2023", "node_id": "...", "quote": "..."}
  ],
  "confidence": 0.92,
  "review_status": "auto|needs_review",
  "stage_version": "dictionary.llm.v1"
}
```

**Rejection record schema (`rejected.jsonl`):**

```json
{
  "candidate_id": "...",
  "surface": "...",
  "rejection_reason": "boilerplate|generic_phrase|duplicate_of:<term_id>|insufficient_evidence|out_of_scope",
  "notes": "<one sentence>",
  "stage_version": "dictionary.llm.v1"
}
```

The agent's contract (codified in `SKILL.md`):

1. Process candidates in batches sized for the context window; never modify already-written term rows in a later batch (append-only within a run; merge across runs via `term_id`).
2. Always cite ≥1 `source_quote` taken verbatim from `evidence`. No synthesis without a quote.
3. Merge candidates that refer to the same concept under one `term_id` (acronym + expansion is the canonical case).
4. Tag `review_status=needs_review` when evidence is contradictory across docs or when the term is jurisdiction-specific and might not warrant a cross-doc canonical form.

**Stage version:** `dictionary.llm.v1`.

### Make-target changes

- `make dictionary` becomes `make dictionary-triage` (Stage A, deterministic, runs in CI).
- A new `make dictionary-extract` is documented as **agent-driven**: it prints instructions to run the OpenCode agent and does not itself call an LLM. This keeps CI green and the convention with `enrich` semantic side-cars consistent.
- `make report` learns to read both `candidates.jsonl` and (if present) `terms.jsonl`.

## Trade-offs accepted

- `terms.jsonl` is not regenerable in CI. This is consistent with `semantic_enrichment.jsonl` and is explicitly preferred over an SDK dependency in the package.
- Symlink indirection adds one install step. Mitigated by a `scripts/install_opencode_links.sh` (or equivalent Make target) and a note in `AGENTS.md`.
- Stage A's noun-phrase heuristic will still over-generate; we rely on the evidence floor and Stage B's LLM judgment to clean up. This is the explicit point of the triage architecture.

## Follow-ups

- IP01 sequences the work into phases with checkpoints.
- A separate sprint may refine the enrich stage's definition extractor (currently leaks "Text of Common Rule X" templates into `definitions`). Out of scope here.

## Revisions

- 2026-05-24: Skill/agent location split. Skill stays symlinked from `.agents/skills/`; agent file authored directly under `.opencode/agent/` because OpenCode does not hot-reload agent definitions (restart required either way, so symlink indirection buys nothing for the agent file).
