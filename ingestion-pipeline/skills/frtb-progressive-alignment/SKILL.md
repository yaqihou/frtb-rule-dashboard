---
name: frtb-progressive-alignment
description: Progressive LLM-powered FRTB alignment. Use by the ingestion orchestrator when archiving legacy BM25/BCBS-anchor alignments and authoring coarse subsection/group-level alignments with strict source citations.
---

# FRTB Progressive Alignment

This skill defines the function-specific procedure for replacing noisy
clause-level lexical alignment with coarse, auditable, LLM-authored alignment.

The orchestrator decides when to use this skill. This skill defines how to run
the function.

## Motivation

The current lexical alignment uses BCBS as an anchor to connect other rule
texts. Review showed that this produces poor alignments. The likely cause is
that rules differ in order, drafting style, and level of detail, so direct
clause-to-clause matching is fragile.

Progressive alignment starts at a coarser level: subsection, section group, or
topic group. Runtime/detail extraction then drills down in two LLM stages: first
semantic group generation within each already-bounded source section, then
alignment between validated groups. Never create drill-down groups by code from
paragraph markers such as `1.` or `(a)`; code may package raw nodes and validate
coverage, but semantic boundaries must be authored by the LLM from the text.

## Scope

In scope:

- Archive legacy lexical alignment outputs.
- Define coarse alignment units from parsed nodes.
- Use LLM judgment to align units across documents.
- Use LLM judgment to define semantic meaningful groups (SMGs) within each
  already-aligned source section/member before aligning those groups.
- Require parsed node IDs, source hashes, and verbatim quotes for every claim.
- Produce alignment outputs that deterministic validators can audit.

Out of scope:

- Parser-quality remediation, except logging limitations found during review.
- User-facing dashboards or final comparison reports.
- Adding LLM calls to `frtb_align` Python code.
- Treating LLM relation labels as final legal conclusions.

## Proposed Output Layout

```text
data/alignments/archive/
  <archive_id>/
    manifest.json
    *.jsonl

data/alignments/progressive/
  units/
    BCBS.jsonl
    EU.jsonl
    US_NPR_2023.jsonl
    US_NPR_2026.jsonl
  runs/
    <run_id>/
      manifest.json
      topic_alignments.jsonl
      unmatched_units.jsonl
      validation_report.json
  drilldown/
    raw_input/
      <PAIR>.json
    semantic_groups/
      <PAIR>.json
      <PAIR>.coverage.json
    group_alignments/
      <PAIR>.json
      <PAIR>.coverage.json
```

## Alignment Unit Contract

An alignment unit is a coarse source slice. It may be a section, subsection, or
curated paragraph group.

Suggested fields:

```json
{
  "unit_id": "EU:unit:Article.325ae",
  "doc_id": "EU",
  "scope": "market-risk",
  "granularity": "section",
  "heading_label": "Article 325ae",
  "heading": "Risk weights for general interest rate risk",
  "node_ids": ["EU:Article.325ae", "EU:Article.325ae:p1"],
  "source_hashes": ["sha256:..."],
  "source_urls": ["https://..."],
  "text_excerpt": "..."
}
```

Rules:

- `node_ids` must exist in `data/parsed/<DOC>/*.jsonl`.
- `source_hashes` must equal the current parsed node hashes.
- Units should preserve document order within each doc.
- Units should be large enough to capture drafting-order differences but small
  enough for precise source review.

## Progressive Alignment Contract

Suggested fields:

```json
{
  "alignment_id": "pa.eu_us2026.sbm_delta.001",
  "topic_label": "Delta sensitivities for GIRR",
  "relation": "partial_overlap",
  "members": [
    {
      "doc_id": "EU",
      "unit_ids": ["EU:unit:Article.325ae"],
      "node_ids": ["EU:Article.325ae"],
      "source_hashes": ["sha256:..."]
    },
    {
      "doc_id": "US_NPR_2026",
      "unit_ids": ["US_NPR_2026:unit:§__.209"],
      "node_ids": ["US_NPR_2026:§__.209"],
      "source_hashes": ["sha256:..."]
    }
  ],
  "source_quotes": [
    {
      "doc_id": "EU",
      "node_id": "EU:Article.325ae:p1",
      "quote": "..."
    }
  ],
  "rationale": "Short source-grounded explanation.",
  "confidence": 0.74,
  "needs_human_review": false,
  "method": "alignment.progressive.llm.v1"
}
```

Allowed `relation` labels:

- `equivalent_topic`
- `partial_overlap`
- `related_topic`
- `doc_specific`
- `no_match`
- `needs_review`

## Deterministic Validator Meaning

The validator is not a semantic oracle. It must not decide whether the LLM's
alignment judgment is legally correct.

It checks auditability and grounding only:

- Schema validity.
- Referenced unit IDs exist.
- Referenced node IDs exist in parsed data.
- Source hashes are fresh.
- Every quote appears verbatim or whitespace-normalized in the referenced node.
- Relation labels are from the allowed enum.
- Every unit is either represented in `topic_alignments.jsonl` or listed in
  `unmatched_units.jsonl`.
- Manifest source hashes match the input unit files.
- There are no rationale/summary fields without at least one source reference.
- For drill-down SMGs, every input node is either assigned to exactly one SMG or
  explicitly listed as omitted with a reason; no node may silently disappear.
- For group alignment, every SMG is either represented in a group alignment or
  listed as unmatched; no SMG may silently disappear.

It cannot verify:

- legal equivalence;
- semantic correctness of the relation;
- whether the chosen granularity is optimal.

## Drill-Down Contracts

After section-level/pairwise alignment has been accepted, drill down in two
separate stages.

### Semantic Meaningful Group (SMG) Contract

An SMG is authored by the LLM from raw parsed nodes inside one already-bounded
member of a section alignment.

```json
{
  "alignment_id": "pa.eu_us2026.004",
  "pair_key": "EU__US_NPR_2026",
  "doc_id": "US_NPR_2026",
  "unit_ids": ["US_NPR_2026:unit:§__.206"],
  "method": "alignment.progressive.semantic_groups.llm.v1",
  "groups": [
    {
      "group_id": "pa.eu_us2026.004.US_NPR_2026.smg01",
      "group_label": "Delta capital requirement",
      "node_ids": ["US_NPR_2026:§__.206:p19", "US_NPR_2026:§__.206:p20"],
      "summary": "Delta risk weighting, within-bucket aggregation, and across-bucket aggregation.",
      "rationale": "These nodes all describe delta capital requirement mechanics.",
      "confidence": 0.88
    }
  ],
  "omitted_nodes": [
    {
      "node_id": "US_NPR_2026:§__.206:formula1",
      "reason": "Formula node omitted from semantic grouping but remains available for source review."
    }
  ]
}
```

Rules:

- Input to the LLM must be raw parsed nodes (`node_id`, kind, heading, text,
  hash/source), not code-derived subgroups.
- The LLM chooses group boundaries based on semantics and must list exact
  `node_ids` in each group.
- Code may validate that all input node IDs are either in exactly one group or
  in `omitted_nodes`; code must not choose group boundaries.
- Do not use marker labels like `2. I` or `(a) P` as group labels. Group labels
  should be semantic, e.g. `Curvature capital requirement`, `Correlation
  scenarios`, `Competent authority permission`.

### Group Alignment Contract

Only after SMGs pass deterministic coverage validation, align groups across
documents.

```json
{
  "alignment_id": "pa.eu_us2026.004",
  "pair_key": "EU__US_NPR_2026",
  "method": "alignment.progressive.group_alignment.llm.v1",
  "group_alignments": [
    {
      "group_alignment_id": "pa.eu_us2026.004.ga01",
      "group_label": "Curvature capital requirement",
      "relation": "equivalent_topic",
      "member_groups": [
        {
          "doc_id": "EU",
          "group_ids": ["pa.eu_us2026.004.EU.smg02"],
          "node_ids": ["EU:Article.325g:p1"]
        },
        {
          "doc_id": "US_NPR_2026",
          "group_ids": ["pa.eu_us2026.004.US_NPR_2026.smg03"],
          "node_ids": ["US_NPR_2026:§__.206:p29"]
        }
      ],
      "rationale": "Both groups define the curvature capital calculation for option-like positions.",
      "confidence": 0.84
    }
  ],
  "unmatched_groups": [
    {
      "doc_id": "EU",
      "group_ids": ["pa.eu_us2026.004.EU.smg05"],
      "reason": "EU-specific supervisory process with no counterpart in this US section pair."
    }
  ]
}
```

Rules:

- Group alignment input must be validated SMGs, not raw nodes and not
  code-derived marker groups.
- Every SMG must be represented in `group_alignments` or `unmatched_groups`.
- If group labels or summaries conflict with node text, mark `needs_review`
  instead of forcing a match.

## Procedure

### 1. Archive Legacy Alignments

Before producing progressive outputs, archive existing lexical alignment files
instead of deleting them. Preserve their hashes and file names in an archive
manifest.

Do not modify archived files after archival.

### 2. Build Or Inspect Units

Use parsed data as the source of truth. If deterministic unit-builder code does
not exist yet, manually inspect bounded sections and propose the unit contract
before authoring bulk output.

### 3. Align Coarsely

Process small batches by topic or neighboring document order. Avoid dumping
entire corpora into one prompt.

For every proposed alignment:

- cite unit IDs and node IDs;
- include exact source quotes for claims;
- explain whether the alignment is equivalent, partial, related, or doc-specific;
- mark uncertainty as `needs_review` rather than forcing a match.

### 4. Drill Down With Two LLM Passes

For each accepted section/pairwise alignment:

1. Package raw parsed nodes for each member. Do not pre-group them by code.
2. Ask the LLM to generate SMGs separately for each member.
3. Run deterministic SMG coverage validation.
4. Ask the LLM to align validated SMGs across the two documents.
5. Run deterministic group-alignment coverage validation.

If manual review finds bad group membership, archive the drill-down run and redo
from raw nodes. Do not patch by marker heuristics.

### 5. Validate Deterministically

Run the provenance validator once implemented. Until code exists, manually
check node existence, hashes, and quotes for any pilot output and document the
manual checks.

### 6. Report

Summarize:

- archived legacy files;
- unit counts by doc;
- alignment counts by relation;
- unmatched units;
- validation status;
- human-review items;
- parser limitations discovered but deferred.

## Parser-Limitation Logging

When alignment review exposes parser polish issues, log them separately from
alignment output. Example: EU Article `325ae` may contain table content extracted
as plain text but not registered in `tables[]`. Treat this as a parser backlog
item, not a blocker for progressive alignment unless the missing structure makes
source citation impossible.
