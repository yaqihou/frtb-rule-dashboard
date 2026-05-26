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
topic group. Runtime/detail extraction can then be performed from the aligned
source units, but only with exact references back to original parsed text.

## Scope

In scope:

- Archive legacy lexical alignment outputs.
- Define coarse alignment units from parsed nodes.
- Use LLM judgment to align units across documents.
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

It cannot verify:

- legal equivalence;
- semantic correctness of the relation;
- whether the chosen granularity is optimal.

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

### 4. Validate Deterministically

Run the provenance validator once implemented. Until code exists, manually
check node existence, hashes, and quotes for any pilot output and document the
manual checks.

### 5. Report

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
