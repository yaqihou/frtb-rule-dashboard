# DR01 — Progressive Alignment And Ingestion Agent Design

## Context

The parsed data is broadly usable, but it still has parser-polish issues. One
example is EU Article `325ae`, where table content can appear in plain `text`
without being registered in `tables[]`. This is a known limitation for later
parser remediation, not the current phase's focus.

The larger current problem is alignment quality. The existing implementation
uses lexical/BM25 alignment with BCBS as an anchor across rule texts. Manual
review showed the results are not good enough for user-facing navigation or
legal comparison. The likely causes are different drafting order, different
granularity, and different detail placement across BCBS, EU, and US texts.

## Decision

1. Archive current alignment data before replacing it.
2. Implement a new progressive alignment approach focused on coarse units:
   section, subsection, or paragraph groups.
3. Use LLM judgment for semantic alignment decisions.
4. Keep deterministic code responsible for packaging, manifests, source-node
   lookup, hash/quote validation, and audit reports.
5. Add a function-specific `frtb-progressive-alignment` skill.
6. Remove the general `frtb-ingestion-pipeline` skill because it duplicated the
   orchestrator. The orchestrator now owns pipeline-level how/when guidance;
   skills own function-specific procedures.

## Deterministic Validator Meaning

The validator is an audit gate, not a semantic oracle. It does **not** decide
whether an LLM alignment is legally or semantically correct.

It should check:

- schema validity;
- referenced unit IDs exist;
- referenced parsed `doc_id + node_id` pairs exist;
- referenced source hashes are fresh;
- source quotes appear verbatim or whitespace-normalized in referenced nodes;
- relation labels belong to the allowed enum;
- every alignment unit is either included in an alignment row or explicitly
  listed as unmatched;
- run manifest source hashes match input unit files;
- no rationale/detail field exists without source references.

It cannot check:

- legal equivalence;
- semantic correctness of a relation label;
- whether the selected alignment granularity is optimal.

## Skill/Agent Boundary

The ingestion module should have one agent:

- `frtb-pipeline-orchestrator`

The orchestrator decides when to use functions and manages the full ingestion
workflow. It contains the general pipeline/domain guidance that was previously
duplicated in the broad ingestion skill.

Function-specific skills provide procedures:

- `frtb-dictionary-extraction` — Stage B dictionary curation from Stage A
  candidates.
- `frtb-progressive-alignment` — coarse LLM-powered alignment and provenance
  discipline.

This avoids duplicate agent-like skills while still keeping complex procedures
modular.

## Progressive Alignment Sketch

Proposed output layout:

```text
data/alignments/archive/<archive_id>/
data/alignments/progressive/units/<DOC>.jsonl
data/alignments/progressive/runs/<run_id>/topic_alignments.jsonl
data/alignments/progressive/runs/<run_id>/unmatched_units.jsonl
data/alignments/progressive/runs/<run_id>/validation_report.json
```

Suggested relation labels:

- `equivalent_topic`
- `partial_overlap`
- `related_topic`
- `doc_specific`
- `no_match`
- `needs_review`

Every alignment row should carry node references, current hashes, and exact
source quotes sufficient for validation and human review.

## Consequences

- Legacy lexical alignments remain available as archived retrieval artifacts,
  but they should not be presented as reviewed alignment.
- LLM-powered alignment is allowed only in the orchestrator/skill harness, not
  inside Python package code.
- Parser-polish issues discovered during alignment review should be logged as
  known limitations unless they block source citation.
- Query-layer dashboards/reports should consume validated progressive alignment
  artifacts once available, not raw legacy BM25 rows.
