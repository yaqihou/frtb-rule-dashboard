# Query & Data Use Layer — Design Plan

> Status: design / brainstorm. **Not** an implementation plan. The next document (`IP01-…`) will be the implementation plan, written only after this design is locked.

## 1. Scope

Based on the parsed data, we would like to set up a layer on top of it to expose the corpus to an LLM so a user can query in natural language and get data-driven analysis results.

This sprint assumes the parsed, enriched, aligned, and dictionary artifacts are provided by upstream pipeline work. It does **not** implement or upgrade the enrichment pipeline; it focuses on the query service, agent/application surface, skills, and user-facing access patterns built on top of those artifacts.

To give an advanced example: the user may ask *"Summarize the difference between US NPR 2026 and EU rules"*. Our pipeline does not produce a direct EU↔US alignment, but it does produce **BCBS↔US** and **BCBS↔EU** alignments. The query layer must therefore support *BCBS-anchored transitive reasoning* and be honest about the resulting uncertainty.

### 1.1. 1 Goals

- Let an LLM answer questions like:
  - "What does MAR21.1 say, and where does US NPR 2026 implement it?"
  - "Summarize the difference between US NPR 2026 and EU rules on the residual risk add-on."
  - "List terms defined differently across the three rulebooks."
- Keep all synthesis (summaries, diffs, narrative) in the LLM via skills.
- Keep the data/query service **deterministic, read-only, and citation-first**.

### 1.2. 2 Non-goals (this phase)

- No re-ranking with embeddings (BM25 + keyword only; pluggable later).
- No parser, enrichment, alignment, or dictionary generation changes; those artifacts are upstream inputs for this layer.
- No write paths or shell exposure from the query service.
- No LLM-graded eval scoring; deterministic assertions only.

## 2. Codebase boundary (important)

The new code lives in a **separate library/package**, *not* inside `frtb_align`.

- `src/frtb_align/` stays scoped to the ingestion pipeline (parse / enrich / align / dictionary / report). Data-processing only.
- The new layer is a separate top-level package (working name: `frtb_query` — final name TBD). It depends on the JSONL artifacts produced by `frtb_align` and on the Pydantic models in `frtb_align.common.schema`, but is otherwise independent.

Proposed repository layout for the new layer:

```
src/
  frtb_align/              # unchanged: ingestion pipeline
  frtb_query/              # NEW: query service + client (separate package)
    __init__.py
    server.py              # MCP server entrypoint
    indices.py             # in-memory BM25 / keyword / alignment indices
    bridging.py            # BCBS-anchored transitive logic
    models.py              # response models (reuses frtb_align.common.schema)
    client.py              # thin typed client for tests + skills
.agents/
  skills/
    <skill-name>/SKILL.md  # progressive-disclosure skill specs
.github/
  agents/
    frtb-rule-analyst.agent.md  # GitHub Copilot custom agent
tests/
  test_query_service.py
  agent_evals/<skill>/cases.yaml
```

`pyproject.toml` will expose `frtb_query` as a second package in the same project (single `uv` workspace, single lockfile) so we don't manage two repos.

## 3. Deliverables

The main deliverables are the custom Agent and Agent Skill definitions, and auxiliary libraries to let the LLM understand the data structure we defined, how to query the data and get the analysis results.

1. **Query Service (MCP)** — long-lived process that loads the JSONL artifacts once and exposes a small, typed set of MCP tools. MCP is chosen (over FastAPI) because the agent hosts we target consume MCP natively. Tools are read-only and always return provenance. Running it as a server (not file-reads-per-call) avoids reloading data and keeps query latency low.
2. **Custom Agent Definition** — a named FRTB rule-analysis agent. For GitHub Copilot, use `.github/agents/frtb-rule-analyst.agent.md`; for opencode, add an equivalent host-specific wrapper if needed. The agent describes corpus topology, data-quality caveats, the citation contract, the skill catalog, and refusal/escalation rules.
3. **Agent Skills** — progressive-disclosure skill specs (`.agents/skills/<name>/SKILL.md`) loaded on demand based on trigger phrases. Each skill is a focused playbook with a tool-call recipe and output template, designed against the data structure defined by `frtb_align`.
4. **Auxiliary client library** — typed Python client (`frtb_query.client`) used by tests and skill harnesses, sharing Pydantic models with the server.

## 4. Locked design decisions

| Topic | Decision |
|---|---|
| Service runtime | **MCP only.** No FastAPI. |
| Agent hosts | **opencode** and **GitHub Copilot agent**. Define one canonical FRTB rule-analysis agent concept, with host-specific thin wrappers when required. Skills stay portable in `.agents/skills/<name>/SKILL.md`. |
| Retrieval | **BM25 + keyword only.** Pluggable index abstraction so embeddings can be added later without changing tool signatures. |
| Sprint scope | **Query and application layer only.** Treat parsed, enriched, aligned, and dictionary artifacts as upstream inputs. |
| Bridging policy | **Return both legs, no fabricated combined score.** `bridge_alignments` returns the two `AlignmentRecord`s (A→BCBS, BCBS→B) plus the bridging BCBS anchor. The skill/LLM is responsible for hedging. Keeps the service deterministic and honest. |

## 5. Architecture sketch

```
┌──────────────────────────────────────────────────────────┐
│ User (chat / CLI / IDE)                                  │
└──────────────────────┬───────────────────────────────────┘
                       │ natural language
┌──────────────────────▼───────────────────────────────────┐
│ FRTB Rule Analyst custom agent                            │
│  - corpus topology, caveats, citation contract, catalog   │
└──────────────────────┬───────────────────────────────────┘
                       │ skill invocation (progressive disclosure)
┌──────────────────────▼───────────────────────────────────┐
│ Agent Skills (SKILL.md per skill)                         │
│  lookup-clause, find-counterpart, bridge-eu-us,           │
│  topic-search, term-dictionary, summarize-section,        │
│  diff-summary                                             │
└──────────────────────┬───────────────────────────────────┘
                       │ MCP tool calls
┌──────────────────────▼───────────────────────────────────┐
│ frtb_query MCP server (warm in-memory indices)            │
│  - JSONL loaded once into Pydantic models                 │
│  - BM25 + keyword + alignment graph + term map            │
│  - read-only; every result carries provenance             │
└──────────────────────┬───────────────────────────────────┘
                       │ read-only
        data/{parsed, enriched, alignments, dictionary}
```

Key principle: **the service returns evidence, never prose.** Synthesis is the LLM's job; determinism and testability are the service's job.

## 6. MCP tool surface (draft)

All inputs/outputs are JSON. Every result row includes `provenance = {doc_id, node_id, source.url, source.anchor, hash}` so the agent can cite.

| Tool | Purpose | Input | Output |
|---|---|---|---|
| `get_node` | Fetch one node + its enriched view | `doc_id, node_id` | `Node + EnrichedNode + url` |
| `get_node_context` | Node + parent + siblings + children | `doc_id, node_id, radius` | tree slice |
| `search_nodes` | BM25 + keyword over docs / scopes | `query, doc_ids?, scopes?, top_k` | `[{node_ref, score, snippet}]` |
| `list_alignments` | Alignments for an anchor | `anchor_doc_id, anchor_node_id, target_doc_id?, min_score?, top_k` | `[AlignmentRecord]` |
| `bridge_alignments` | Transitive via BCBS — both legs only, no combined score | `src_doc_id, src_node_id, dst_doc_id, top_k` | `[{leg_a, leg_b, bcbs_anchor}]` |
| `lookup_term` | Dictionary lookup (fuzzy + normalized) | `term, fuzzy=true` | `[DictionaryTerm]` + occurrences |
| `compare_topic` | Cluster matches across docs by topic/anchor | `topic_or_anchor, doc_ids?` | `[{cluster_id, members: [node_ref]}]` |
| `get_index_stats` | Corpus + alignment metadata for grounding | — | counts, doc IDs, scope inventory, known gaps |

Implementation notes:

- Build at startup:
  - `dict[(doc_id, node_id)] -> Node`
  - `dict[doc_id] -> BM25Okapi` (reuse the tokenizer in `align/run.py`)
  - Forward + **reverse** alignment indices keyed by anchor and candidate
  - Dictionary term map (normalized + fuzzy)
- `bridge_alignments` algorithm: for node N in doc A, look up top-K BCBS anchors (reverse index); for each anchor, look up alignments into doc B; return the pairs as `(leg_a, leg_b, bcbs_anchor)`. No combined score.
- Read-only; no mutation endpoints; no shell tool exposed to the agent
  (keeps OWASP surface small).

## 7. Custom agent definition

Define a named FRTB rule-analysis agent rather than relying on a generic `AGENT.md` instruction file. For GitHub Copilot, the planned file is `.github/agents/frtb-rule-analyst.agent.md`; opencode can receive a thin host-specific wrapper if its agent format differs. The content should stay short (~80–150 lines), covering:

- **Corpus topology**: BCBS MAR, US NPR 2023, US NPR 2026, EU CRR-575; scopes (`market-risk`, `cva`, `other`, `commentary`).
- **Bridging rule**: EU↔US alignments **only exist via BCBS**; the agent must explicitly say so when bridging.
- **Data-quality caveats**: alignments are first-pass BM25; relations are heuristic candidates; EU corpus today covers Articles 325* and 326–361 only.
- **Citation contract**: every factual claim must reference `doc_id + node_id + url`.
- **Skill catalog**: one-line trigger description per skill (progressive disclosure).
- **Refusal/escalation**: when no alignment exists at sufficient confidence, say so explicitly; never invent rule text.

## 8. Skills (progressive disclosure)

Each skill is a focused playbook with: trigger phrases, required inputs, tool-call sequence, output template, failure modes, and a small eval set.

1. **`lookup-clause`** — "what does MAR21.1 say" → `get_node` + render.
2. **`find-counterpart`** — "where does US NPR implement BCBS MAR21" → `list_alignments` → `get_node` on top candidates.
3. **`bridge-eu-us`** — "compare EU vs US NPR 2026 on …" → `bridge_alignments` (BCBS bridge), then synthesize a hedged diff with explicit confidence labels and citations of both legs.
4. **`topic-search`** — fuzzy topic queries → `search_nodes` then cluster across docs.
5. **`term-dictionary`** — definitional questions → `lookup_term` + cross-doc occurrences.
6. **`summarize-section`** — render an existing chapter → section → paragraph summary chain from enriched data.
7. **`diff-summary`** — structured diff for an aligned cluster:
   identical / similar / divergent / missing.

## 9. Phased delivery

| Phase | Output | Acceptance |
|---|---|---|
| **P1 — MCP service skeleton** | `frtb_query.server` exposing `get_node`, `get_node_context`, `search_nodes`, `list_alignments`, `lookup_term`, `get_index_stats`. In-memory indices built at startup. | Per-tool golden JSON tests; service starts in < 3 s on full corpus. |
| **P2 — Bridging + topic clustering** | `bridge_alignments`, `compare_topic`, reverse-alignment index. | Snapshot tests for selected BCBS anchors bridged into US 2026 and EU. |
| **P3 — Custom agent definition** | Named FRTB rule-analysis agent definition for GitHub Copilot, plus opencode wrapper if needed. | Reviewed; lints clean; under length budget; explicitly references MCP tools and citation rules. |
| **P4 — Skills** | One `SKILL.md` per skill in `.agents/skills/<name>/`, with eval prompts under `tests/agent_evals/`. | Each skill passes its eval cases (tool-call sequence + required citations). |
| **P5 — Make targets + report** | `make serve-mcp`, `make agent-eval`; extend `make report` with service stats and skill eval pass-rate. | Targets work; report renders. |

P1–P2 are pure query-service code + tests over upstream artifacts. P3–P4 wire the user-facing agent and skills. P5 is integration polish.

## 10. Testing strategy

- **P1/P2**: golden JSON tests per tool in `tests/test_query_service.py` against a tiny corpus subset.
- **P4**: per-skill eval set under `tests/agent_evals/<skill>/cases.yaml` containing `prompt + expected tool-call sequence + assertions`. A small harness (`scripts/run_skill_evals.py`) executes them. No LLM-graded answers in this sprint.

## 11. Risks & honest caveats (must be encoded in the custom agent)

- **Alignment is BM25-only today.** Agent must surface `score` and `relation`, and must never claim semantic equivalence without citing the underlying record.
- **Transitive bridging amplifies noise.** We expose both legs separately; the agent hedges in narrative.
- **EU corpus is partial** (Articles 325* + 326–361 only). The agent must say *"not in current EU corpus"* rather than imply absence from the regulation itself.
- **Upstream artifact quality**: the query layer must surface available provenance and metadata for upstream parsed, enriched, aligned, and dictionary artifacts rather than implying stronger guarantees than those artifacts provide.
- **Read-only service**: no write paths, no shell exec, no mutation tools.

## 12. Open follow-ups (not blockers, flagged for visibility)

1. Final name for the new package (`frtb_query` vs. alternative).
2. Reverse-alignment index lives only in memory; if we later persist it, define its file layout in `config/pipeline.yaml`.
3. EU corpus gap (Articles 362–377) should be exposed via `get_index_stats` so skills can reference it.
4. Confirm the exact opencode custom-agent wrapper format, if different from the GitHub Copilot `.agent.md` file.
5. Whether to add an embeddings ranker in a follow-up sprint, behind the pluggable index abstraction.

## 13. Next step

Once this design is locked, write `IP01-query-and-agent.md` in this folder with the per-phase file-level task list and acceptance criteria, following the workspace's phase-gate convention (`IP` → `IR` → `VR`).
