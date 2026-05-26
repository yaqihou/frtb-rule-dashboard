# IR01 - Sprints 04-08 Executable Pipeline

## Built

- Added enrichment schema and deterministic enrichment stage with cache keys under `data/.cache/llm/`.
- Added prompt files `prompts/summarize_clause.v1.md` and `prompts/summarize_section.v1.md`.
- Added BM25 alignment from BCBS market-risk anchors to `US_NPR_2023`, `EU`, and `US_NPR_2026`.
- Added heuristic dictionary extraction over enriched summaries and definitions.
- Added HTML report generation summarizing parse, enrich, alignment, and dictionary outputs.
- Added generated-output validation tests for enriched nodes, alignment records, and dictionary terms.

## Outputs

- `make enrich DOC=BCBS`: `{'cva': 92, 'market-risk': 457, 'other': 105}`.
- `make enrich DOC=US_NPR_2023`: `{'commentary': 1510, 'cva': 272, 'market-risk': 1136, 'other': 117}`.
- `make enrich DOC=EU`: `{'market-risk': 648}`.
- `make enrich DOC=US_NPR_2026`: `{'commentary': 3200, 'cva': 297, 'market-risk': 1012, 'other': 97}`.
- `make align`: `{'EU': 2285, 'US_NPR_2023': 2285, 'US_NPR_2026': 2285}`.
- `make dictionary`: `5044` terms.
- `make report`: wrote `reports/run_20260522T142442Z.html` during validation.

## Deviations

- Sprint 04 originally called for external LLM enrichment. This implementation is deterministic heuristic enrichment with prompt/model/cache metadata because no external LLM provider credential path is available in the repo.
- Sprint 05 originally called for an LLM precision-pass classifier and gold-set precision target. This implementation emits BM25 lexical candidate alignments and marks labels as machine-generated candidates.
- Sprints 06-08 were collapsed into one executable first pass to satisfy the instruction to keep pushing through the remaining plan.
