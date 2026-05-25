# DR03 — Per-doc dictionary output layout

**Status:** Accepted
**Date:** 2026-05-24
**Sprint:** `workspace/2026-05-24-llm-dictionary-extraction/`
**Supersedes (in part):** DR02 §3 "File layout"
**Discovered during:** Phase 2 implementation (IR03)

## Context

DR02 specified a single combined output for the triage stage:

```
data/dictionary/
  candidates.jsonl
  candidates_dropped.jsonl
  candidates_index.json
```

with each row carrying a `docs: [...]` field to disambiguate provenance. During Phase 2 implementation we instead chose a per-doc layout:

```
data/dictionary/
  BCBS/{candidates.jsonl, candidates_dropped.jsonl, candidates_index.json}
  EU/{...}
  US_NPR_2023/{...}
  US_NPR_2026/{...}
```

This DR records the change before Phase 3 plans Stage B output around it.

## Decision

Adopt the per-doc layout for both Stage A (triage) and Stage B (LLM extraction) outputs. Stage B will produce:

```
data/dictionary/
  BCBS/{terms.jsonl, rejected.jsonl, terms_index.json}
  EU/{...}
  US_NPR_2023/{...}
  US_NPR_2026/{...}
  cross_doc/{terms.jsonl, terms_index.json}   # merged view, built in Phase 4
```

The `cross_doc/` directory is a post-processing artifact: per-doc `terms.jsonl` files are the source of truth, and a small merge step (`make dictionary-merge`, planned in Phase 4) unions them by canonical term and emits the cross-doc view.

## Rationale

1. **Convention parity.** `data/parsed/<DOC>/` and `data/enriched/<DOC>/` already use per-doc layout. A single combined `data/dictionary/candidates.jsonl` would be the only outlier in the pipeline.
2. **Per-doc reruns are cheap.** `make dictionary-triage DOC=BCBS` regenerates a single doc's candidates without touching the others. With a combined file, every rerun would either rewrite the whole file or require append-with-replace logic.
3. **Stage B agent prompts scope naturally to one doc.** The LLM extraction step in Phase 3 batches candidates per doc; a per-doc input file maps 1:1 onto each agent invocation and keeps prompt context small.
4. **Cross-doc merge is straightforward.** Acronym + canonical-term merging across docs (the main reason DR02 proposed a combined file) is better done as an explicit Phase 4 merge step on Stage B output, not by collapsing Stage A's raw evidence.
5. **Reviewability.** Per-doc candidate files map directly to per-doc enriched files, making it easy to audit which enrichment row produced which candidate.

## Trade-offs

- **Cross-doc evidence is split across files.** Stage A currently sets `docs: [BCBS, US_NPR_2023]` on a candidate when the surface appears in both, but the candidate row itself lives in *both* per-doc files (with different evidence rows). This is intentional: Stage B can read both per-doc files when reasoning about a cross-doc surface, and the merge step in Phase 4 will unify them by canonical term.
- **Slight write amplification.** A surface present in all four docs produces four candidate rows instead of one. Acceptable: total Stage A output is 2,537 rows across 4 docs vs. ~5,043 in the retired regex stage.
- **DR02 §3 is now partially obsolete.** That section should be read as superseded by this DR; the rest of DR02 (algorithm, schema field names, Stage B contract) still stands.

## Consequences

- `Candidate.docs` remains list-valued; it records all docs where this surface appears, so Stage B can decide cross-doc merging without re-scanning Stage A inputs.
- Phase 3 `terms.jsonl` will follow the same per-doc layout. The agent processes one doc at a time.
- Phase 4 adds a deterministic Python `dictionary-merge` step that reads per-doc `terms.jsonl` files, unions by `canonical_term` lowercase (with alias resolution from the per-doc rows), and writes `data/dictionary/cross_doc/terms.jsonl`.
- The HTML report (Phase 4) reads from `cross_doc/` for the cross-regime summary and from per-doc files for drill-down.
