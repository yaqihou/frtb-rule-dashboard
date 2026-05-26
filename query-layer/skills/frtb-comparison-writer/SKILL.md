---
name: frtb-comparison-writer
description: Produces topic-cluster comparison cards between EU CRR FRTB and US NPR 2026 market-risk rules. Use when the user asks to draft, refine, or regenerate comparison cards for the EU vs US 2026 report, or when an upstream stage hands off a failed-cards file from the validator. Procedure for the `frtb-comparison-writer` agent.
---

# FRTB Comparison Writer (EU vs US NPR 2026)

This skill defines the procedure for turning per-cluster context bundles into citation-backed `ComparisonCard` rows. Bundle assembly is deterministic Python (`uv run python -m frtb_align.compare context`); card authoring is agent-driven and runs through this skill.

## When to use

- The user asks to draft / refine the EU vs US NPR 2026 market-risk comparison cards.
- The user asks to regenerate cards that failed validation (input: `reports/eu_vs_us2026/cards.failed.jsonl` + matching context bundles).

Do **not** invoke this skill for:

- Running parse / enrich / align (those belong to `frtb-pipeline-orchestrator`).
- Dictionary work (that belongs to the ingestion orchestrator using `frtb-dictionary-extraction`).
- Editing the bundler, taxonomy registry, or schema in `ingestion-pipeline/libs/frtb_align/src/frtb_align/compare/` — those are the input contract.

## Inputs

- `data/compare/eu_vs_us2026/context/<cluster_id>.json` — per-cluster bundle written by the context CLI. Fields:
  - `cluster` — the Cluster registry entry (`cluster_id`, `name`, `bcbs_anchor`, `keywords`, seeds, notes).
  - `eu_nodes[]`, `us2026_nodes[]` — selected parsed nodes with `node_id`, `heading_label`, `text`, `url`, `source_hash`.
  - `alignments_eu_to_us[]`, `alignments_us_to_eu[]` — Layer A rows linking the two sides (each has its own `hash`).
  - `bundle_hash` — sha256 of the canonical bundle JSON; must be recorded in every card produced from this bundle.

Schemas live in `ingestion-pipeline/libs/frtb_align/src/frtb_align/compare/schema.py`: `ComparisonCard`, `AnchorRef`, `Provenance`, `AbsenceEvidence`.

## Output contract

For each cluster processed, append to the in-progress JSONL **inside the scratch directory** `reports/eu_vs_us2026/.in_progress/cards.jsonl`. On clean validation, atomically rename to `reports/eu_vs_us2026/cards.jsonl`.

Hard rules (the validator in `frtb_align.validate` enforces all of these):

1. **Anchor existence and freshness.** Every `node_id` referenced in `eu_anchors` or `us2026_anchors` must exist in the corresponding `data/parsed/<DOC>/market-risk.jsonl`, and the embedded `source_hash` must equal the parsed node's `hash` at validation time. Copy `source_hash` directly from the bundle.
2. **Verbatim quote rule.** Any text inside ASCII double quotes (`"..."`) in `summary_eu` / `summary_us2026` / `differences` must appear character-for-character (whitespace-normalised, case-insensitive) in at least one declared anchor of the relevant side. Quoting is for verbatim regulatory wording only; paraphrase otherwise.
3. **Sentence grounding (v1: sentence-recall).** Each sentence in `summary_eu` / `summary_us2026` / `differences` must be supported by its side's anchors — measured by **sentence-recall** ≥ 0.7, defined as `|sentence_tokens ∩ anchor_tokens| / |sentence_tokens|` over content tokens (stopwords + pure numbers removed) against the concatenated `text` of the side's declared anchors. In effect: at least 70% of the sentence's content vocabulary must appear in the anchors. If a single sentence makes a claim about both sides, both sides must satisfy the threshold independently. `differences` sentences are graded against the union of both sides. There is no embedding fallback in v1; if a paraphrase fails, tighten the wording (reuse vocabulary the source actually uses) or quote the source verbatim.
4. **Coverage symmetry for absence claims.** A sentence in `differences` that uses absence language (e.g. "no equivalent", "not present", "absent", "does not", "no corresponding") must come with `provenance.absence_evidence` showing `max_alignment_score < threshold` for that side. The bundle gives you what you need to compute this from `alignments_*`.
5. **Method pinned.** `method = "compare.eu_us2026.v1"` (the schema default).
6. **Card hash.** `hash = sha256(canonical_json([card_id, cluster, sorted(eu node_ids), sorted(us node_ids), summary_eu, summary_us2026, differences]))`.
7. **One card per (cluster, topic_slice).** A cluster may produce more than one card when its scope decomposes (e.g. `sbm-delta` could split into GIRR / CSR / equity / commodity / FX). Use `card_id` of the form `mr.<cluster>.<slice>` and keep `cluster` equal to the registry id.

## Procedure

### 1. Plan the run

Identify the cluster(s) to write. Default order follows the registry (`uv run python -m frtb_align.compare list-clusters`). For a feedback-loop re-run, only process clusters that contain at least one failed card.

For each cluster, ensure the context bundle exists. If missing or stale, regenerate:

```
uv run python -m frtb_align.compare context --cluster <cluster_id>
```

### 2. Read the bundle

For each cluster:

- Load `data/compare/eu_vs_us2026/context/<cluster_id>.json`.
- Note `bundle_hash` — every card you produce for this cluster carries it in `provenance.context_bundle_hash`.
- Skim `cluster.notes` for scope guidance.
- Identify which EU and US 2026 nodes are central (seed-derived) vs. context (alignment-expanded). Section nodes are listed first by the bundler.

### 3. Decompose the cluster into cards

Decide whether to emit one card or multiple cards for the cluster. Multi-card decomposition is appropriate when the cluster covers distinct sub-topics with materially different mappings (e.g. `sbm-delta` → one card per risk class). When in doubt emit one card and add an `open_questions` entry.

### 4. Author each card

For each card:

- Pick the anchor nodes that you will actually cite. Drop bundle nodes you do not use rather than padding `*_anchors[]`.
- Write `summary_eu` and `summary_us2026` as 2–5 sentence paragraphs, each sentence grounded in its side's anchors. Reuse exact regulatory phrasing as quotes where the precise wording matters; paraphrase the rest.
- Write `differences` as 1–4 sentences identifying concrete divergences, alignments, or open mappings. Every sentence must be supported by at least one cited anchor on each side it speaks to.
- Use `open_questions[]` for items you cannot resolve from the bundle (e.g. cross-references to articles outside the cluster, ambiguous mappings, missing seeds).
- For any absence claim, compute `max_alignment_score` by scanning `alignments_eu_to_us` / `alignments_us_to_eu` in the bundle restricted to the relevant subset of nodes. Set `threshold = 10.0` for v1 unless calibration says otherwise; record both numbers in `provenance.absence_evidence`.
- Set `provenance.alignment_ids[]` to the `hash` values of the alignment rows that justify the pairings you cited.
- Compute `card_id` and `hash` per the rules above.

### 5. Write and validate

After all cards for a cluster are drafted, append them to the scratch JSONL. After all targeted clusters are done:

1. Sort `cards.jsonl` by `(cluster, card_id)` for determinism.
2. Run the validator:

   ```
   uv run python -m frtb_align.validate --report eu_vs_us2026
   ```

3. If validation fails, fix the offending cards in scratch (using the violation codes the validator emits) and re-run. Do not weaken the validator.
4. On clean validation, atomically rename scratch over `reports/eu_vs_us2026/cards.jsonl`.
5. Report the per-cluster card counts and any `open_questions` to the user.

## Anti-patterns

- Do not cite a node that is not in the bundle. If the bundle is missing relevant evidence, regenerate it; do not improvise anchors.
- Do not paraphrase content inside `"..."`. Quotes are byte-for-byte from the cited anchor's `text`.
- Do not assert absence on the basis of an empty bundle; the bundle's coverage is finite. Use the alignment scores to support absence claims.
- Do not merge clusters or rename `cluster_id` to make a card fit; emit a new card or open a question.
- Do not call any model from within `frtb_align` Python. This work runs inside the agent harness only.

## Reporting

After each successful run, print:

```
<cluster_id>: cards_added=<N> open_questions=<K> validator=pass
```

When all clusters are complete, print the aggregate totals and list any clusters with `open_questions` for human triage.
