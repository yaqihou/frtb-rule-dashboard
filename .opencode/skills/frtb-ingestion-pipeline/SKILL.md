---
name: frtb-ingestion-pipeline
description: FRTB ingestion pipeline, frtb_align, semantic alignment, parse/enrich/align/report orchestration. Use when running or reviewing the full BCBS/US/EU FRTB ingestion pipeline and agent-assisted semantic alignment workflow. Dictionary extraction is owned by a separate skill (`frtb-dictionary-extraction`).
---

# FRTB Ingestion Pipeline

Use this skill when the user asks to run, inspect, repair, or extend the FRTB ingestion pipeline, including parsing, enrichment, lexical alignment, reporting, and agent-assisted semantic alignment review. Dictionary extraction is out of scope here and is handled by the `frtb-dictionary-extraction` skill.

## Role

Act as a pipeline orchestrator first, then as a semantic reviewer.

The Python package `frtb_align` remains the executable source of truth for deterministic work. Run the code first, inspect its outputs, then perform semantic review against bounded artifacts. Do not replace parsers or pipeline stages with freeform model output.

## Pipeline Order

Run stages in this order unless the user asks for a focused stage:

1. Parse source documents (code, deterministic).
2. Enrich parsed nodes with the lexical Python stage (code, deterministic).
3. Apply agent semantic enrichment over the lexical outputs (LLM, agent-driven, side-car artifacts).
4. Generate lexical alignments (code).
5. Build the HTML report (code).
6. Perform agent semantic review of alignment candidates (LLM, agent-driven, side-car artifacts).
7. Validate outputs and summarize findings.

### Division of labor: code vs. agent

The Python pipeline (`frtb_align`) is deterministic and remains the source of truth for parsing, heuristic enrichment, lexical alignment, and reporting. There is intentionally **no LLM client inside the Python code** — `src/frtb_align/common/llm.py` is a disk-cache wrapper only, and `src/frtb_align/enrich/run.py` only emits the `enrich.lexical.v1` stage.

LLM-powered enrichment and alignment review are performed by **this agent inside the OpenCode harness**, not by Python code calling an external model. The workflow is:

1. Run the code-based stage to produce deterministic candidate artifacts on disk.
2. Read those artifacts in bounded batches into the agent's context.
3. Apply model judgment to refine, classify, or annotate each record.
4. Write the agent's outputs to **side-car JSONL files** alongside the deterministic ones. Never overwrite the deterministic artifacts.

This keeps the deterministic pipeline reproducible from `make` targets alone, while letting LLM polish be re-runnable, auditable, and clearly attributed to the agent run.

## Commands

Use Make targets or `uv run`; this is a uv-managed Python project.

Core commands:

```bash
uv sync --frozen
make parse DOC=BCBS
make parse DOC=US_NPR_2023
make parse DOC=EU
make parse DOC=US_NPR_2026
make enrich DOC=BCBS
make enrich DOC=US_NPR_2023
make enrich DOC=EU
make enrich DOC=US_NPR_2026
make align
make report
make lint
make test
```

Focused commands:

```bash
uv run pytest tests/test_bcbs_parser.py -k <name>
uv run pytest tests/test_pipeline_outputs.py
uv run python -m frtb_align.align --target-doc EU --top-k 5
```

## Deterministic Artifacts

Input/configuration:

- `config/pipeline.yaml`
- `reference/BCBS/MAR - Calculation of RWA for market risk.html`
- `reference/US-NPR-2023-19200.xml`
- `reference/EU-Rule-575-2013.html`
- `reference/US-NPR-2026/US-NPR-2026-05959.xml`
- `reference/US-NPR-2026/US-NPR-2026.html`
- `reference/US-NPR-2026/US-NPR-2026_files/`

Generated outputs:

- `data/parsed/<DOC>/*.jsonl`
- `data/parsed/<DOC>/index.json`
- `data/enriched/<DOC>/*.jsonl`
- `data/enriched/<DOC>/index.json`
- `data/alignments/BCBS_vs_<TARGET>.jsonl`
- `data/alignments/BCBS_index.json`
- `reports/latest.html`

Important schemas live in `src/frtb_align/common/schema.py`:

- `Node`
- `ParseIndex`
- `EnrichedNode`
- `AlignmentRecord`

## Expected Current Counts

Use these as smoke-test expectations, not as hard legal truths:

- Parsed BCBS: `market-risk=457`, `cva=92`, `other=105`.
- Parsed US NPR 2023: `market-risk=1136`, `cva=272`, `other=117`, `commentary=1510`.
- Parsed EU: `market-risk=648`.
- Parsed US NPR 2026: `market-risk=1012`, `cva=297`, `other=97`, `commentary=3200`.
- Lexical alignment from BCBS to each target currently emits `2285` records with default `top-k=5`.

If counts change, inspect source/config/parser changes before assuming a regression.

## Known Parser Boundaries

- BCBS total top-level nodes are 654, but `market-risk.jsonl` has 457 because MAR40, MAR50, and MAR90 route to deferred `other`/`cva` scopes.
- BCBS formulas are mostly SVG image markup with `bcbsformula` classes; parser preserves raw formula HTML while the current schema uses `format="mathml"`.
- Full BCBS footnote bodies may be unavailable in the saved source HTML; `text=null` can be valid.
- US NPR 2023 formulas are `GPH/GID` placeholders with `format="image"` and `image_path=null`.
- US NPR 2023 Subpart F market-risk scope is `§__.201` through `§__.217`; `§__.220` through `§__.225` are deferred CVA.
- US NPR 2026 has a flat Federal Register common-rule layout; Subpart F sections are reconstructed from `SUPLINF` headings.
- US NPR 2026 formula images resolve from XML `GID` values to local PNG assets in `reference/US-NPR-2026/US-NPR-2026_files/`.
- US NPR 2026 source text contains `Revision the definition...`; treat it as the `revise` verb typo.
- EU parsing is limited to present in-scope Article 325* and numeric Article 326-377 IDs from the saved source; the current source jumps from Article 361 to Article 378.

## Agent Semantic Enrichment

After `make enrich DOC=<doc>`, the deterministic outputs at `data/enriched/<DOC>/*.jsonl` carry the `enrich.lexical.v1` stage: short keyword lists, leading-sentence summaries, sentence-grep obligations, and naive definition spans. They are intentionally cheap and reproducible, and they are the **input** to this agent step, not the final enrichment.

In this step the agent re-enriches each node with model judgment and writes a side-car JSONL per document.

### Inputs

- `data/enriched/<DOC>/market-risk.jsonl` (and other scopes if requested)
- corresponding `data/parsed/<DOC>/<scope>.jsonl` for full original text when the lexical summary is insufficient
- optional `data/enriched/<DOC>/index.json` to track per-file counts

### Output path

Write to **side-car** paths, never overwriting the lexical file:

- `data/enriched/<DOC>/semantic_enrichment.jsonl`
- `data/enriched/<DOC>/semantic_enrichment_index.json` (optional, agent-maintained)

If a partial run is interrupted, append-only writes are acceptable as long as each line is a valid JSON object and `node_id` is preserved verbatim.

### Per-node output shape

One JSON object per line, one object per enriched node:

```json
{
  "doc_id": "BCBS",
  "scope": "market-risk",
  "node_id": "MAR10.1",
  "source_stage": "enrich.lexical.v1",
  "agent_stage": "enrich.agent.v1",
  "text_summary": "Plain-language summary of the regulatory obligation in this node.",
  "keywords": ["trading desk", "internal models approach"],
  "obligations": [
    {"actor": "bank", "modal": "must", "text": "..."}
  ],
  "definitions": [
    {"term": "risk factor", "definition": "..."}
  ],
  "cross_references": ["MAR20.3", "MAR30"],
  "confidence": 0.78,
  "needs_human_review": false,
  "reason": "Short factual note about what was refined vs. the lexical."
}
```

Rules:

- Preserve `doc_id`, `scope`, and `node_id` exactly as in the lexical record.
- Prefer empty arrays over fabricated entries; never invent obligations, definitions, or cross-references.
- If the lexical summary is already faithful, the agent may copy it and set `reason` accordingly — do not paraphrase for its own sake.
- Mark legal-interpretation or source-ambiguity cases with `needs_human_review: true` and a short `reason`.

### Batch discipline

The agent — not Python — performs every enrichment call. A full-corpus pass is ~4,200 binding-scope nodes across four documents, so context, resumability, and quality discipline are mandatory, not optional. Follow this protocol exactly.

**Batch sizing**

- Default batch size: 25 nodes. Use 10 for the first batch of any new document or scope as a calibration pass.
- Never process more than 50 nodes per batch.
- One batch = one read of inputs + one write of outputs. Do not interleave batches.

**Context hygiene (mandatory)**

The orchestrator's context window is the bottleneck, not the model's reasoning. Treat every batch as a self-contained transaction:

- Read inputs for the **current batch only**, using `Read` with `offset`/`limit` to fetch exactly the lines you need. Never `Read` an entire `data/enriched/<DOC>/<scope>.jsonl` or `data/parsed/<DOC>/<scope>.jsonl` file in one call.
- Do not re-read prior batches' inputs or outputs. They are on disk and the side-car file is the source of truth for what has been processed.
- After writing a batch, drop its inputs from working memory — refer back to them only by `node_id` if needed.
- Do not echo input records back in chat output. Per-batch chat reports should be a short summary plus counts, not transcripts.

**Resumability protocol**

Every batch must be re-startable from disk state alone. Before starting a batch:

1. Check whether `data/enriched/<DOC>/semantic_enrichment.jsonl` exists. If yes, determine the **highest already-processed `node_id`** by reading only the last ~30 lines of the file (use `bash` `tail` or `Read` with a late `offset`).
2. Compute the next batch's `node_id` range by streaming the lexical JSONL with `offset`/`limit` until you reach `node_id`s greater than the last processed one.
3. Never re-process a `node_id` that already exists in the side-car. If a re-process is intentional, write it to a separate `semantic_enrichment_revisions.jsonl` instead, never duplicate lines in the canonical side-car.

This means a fresh session in a new conversation can pick up exactly where the previous one stopped with no external state beyond the JSONL files.

**Quality discipline**

Long sequential runs degrade silently when the agent starts template-matching instead of reading each clause. Counter that:

- After every 5 batches (≈125 nodes), perform a **self-audit**: re-read the most recent batch's output, verify that `text_summary`, `definitions`, and `obligations` differ in substance across the 25 records (not just in token surface). If three or more records have suspiciously similar phrasing patterns, stop and report drift.
- Never paraphrase a clause whose meaning you do not have full source text for. If the parsed node is truncated or unclear, set `needs_human_review: true` with reason `"insufficient source text"` rather than guessing.
- Section-header nodes (`<id>#<slug>` form) get short stub records at `confidence ≈ 0.6` with empty `obligations`/`definitions`. Do not over-invest reasoning here.

**Phase gates**

Stop and report to Vimacs at each of:

- end of the first 10-node calibration batch for any new document
- end of each document's `market-risk` scope
- end of each full document (all binding scopes)
- any point where the self-audit flags drift, the lexical input looks like a parser regression, or context usage feels tight

Per-batch interactive chatter is wasteful; one report per phase gate is the correct cadence. Do **not** ask permission between batches inside a phase.

**Scope filter**

- Process binding scopes: `market-risk`, `cva`, `other`.
- Skip `commentary` scope entirely across all documents. It is discursive preamble, not normative text, and is out of scope for the alignment workstream.

### Downstream effect

Lexical alignment and the HTML report still consume the **deterministic** `data/enriched/<DOC>/*.jsonl`. The agent semantic enrichment is currently consumed only by alignment review (as richer context) and by humans. Do not wire it into `make align` / `make report` without a code change that owns that contract.

## Semantic Alignment Review

After `make align`, review records as candidate pairs, not final legal equivalence judgments.

Read bounded samples from:

- `data/alignments/BCBS_vs_US_NPR_2023.jsonl`
- `data/alignments/BCBS_vs_EU.jsonl`
- `data/alignments/BCBS_vs_US_NPR_2026.jsonl`
- corresponding `data/enriched/<DOC>/market-risk.jsonl`
- original parsed nodes under `data/parsed/<DOC>/market-risk.jsonl` when the summary is insufficient

For each reviewed pair, classify with this decision set:

- `equivalent`: same regulatory obligation/concept at materially equivalent granularity.
- `partial`: overlapping concept, but missing or extra conditions, scope, formulas, thresholds, or exceptions.
- `related`: same topic area but not a clause-level alignment.
- `no_match`: lexical retrieval artifact or semantically wrong target.
- `needs_human_review`: legal interpretation, source ambiguity, or insufficient evidence.

Use evidence-based reasons:

- Cite `anchor_node_id` and `candidate_node_id`.
- Mention matched concepts, divergences, and missing constraints.
- Prefer short factual explanations over broad summaries.
- Do not claim legal equivalence solely from lexical overlap.

Recommended review output shape:

```json
{
  "anchor_doc_id": "BCBS",
  "anchor_node_id": "MAR...",
  "candidate_doc_id": "EU",
  "candidate_node_id": "art_...",
  "recommended_relation": "partial",
  "confidence": 0.72,
  "evidence": ["..."],
  "reason": "...",
  "needs_human_review": false
}
```

If writing semantic review files, prefer append-only/generated paths such as:

- `data/alignments/semantic_review_queue.jsonl`
- `data/alignments/semantic_review_sample.jsonl`
- `data/alignments/semantic_overrides.jsonl`

Do not overwrite deterministic alignment files unless the Python code has been updated to own that stage.

## Dictionary Extraction

Dictionary extraction is owned by a separate skill (`frtb-dictionary-extraction`) and agent (`frtb-dictionary-extractor`). The legacy regex-based `make dictionary` stage was retired in sprint `workspace/2026-05-24-llm-dictionary-extraction/`. If the user asks for dictionary work, hand off to that skill/agent rather than handling it here.

## Batch Discipline

Semantic review must be bounded and reproducible.

- Review small batches instead of entire JSONL files in one prompt.
- Preserve input IDs exactly.
- Keep one JSON object per line when writing JSONL.
- Include source hashes when available.
- Use stable labels and confidence scores.
- Send uncertain legal or interpretive cases to `needs_human_review`.
- Never silently drop candidate records; route them to reviewed, rejected, or queued outputs.

## Validation

Before reporting completion, run:

```bash
make lint
make test
```

If only documentation or OpenCode assets changed, validation can be limited to reading the created files and checking frontmatter/paths, but state that code tests were not run because no Python code changed.

When generated pipeline outputs change, inspect the relevant indexes and sample records before summarizing.

## Reporting

Summaries should include:

- commands run
- generated or reviewed artifacts
- key counts
- semantic-review sample size and unresolved review queue size
- validation result
- caveats about machine-generated candidates
