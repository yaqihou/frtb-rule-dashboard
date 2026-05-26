---
name: frtb-dictionary-extraction
description: Supporting skill for Stage B of the FRTB ingestion dictionary pipeline. Use by the ingestion orchestrator when extracting or refining dictionary terms from data/dictionary/<DOC>/candidates.jsonl.
---

# FRTB Dictionary Extraction (Stage B)

This skill defines the procedure for turning Stage A triage candidates into a curated, citation-backed dictionary of FRTB terms. Stage A is deterministic Python (`make dictionary-triage`); Stage B is agent-driven by the ingestion orchestrator and uses this skill as its procedure.

## When to use

- The user asks to extract a dictionary, distill candidates into terms, or build `terms.jsonl`.
- The user asks to refresh dictionary output after a parse/enrich/triage run.
- The user asks to spot-check or extend terms for a specific FRTB doc.

Do **not** invoke this skill for:

- Running parse/enrich/align/report (those belong directly to the ingestion orchestrator).
- Editing Stage A triage logic (Python code under `ingestion-pipeline/libs/frtb_align/src/frtb_align/dictionary/`).

## Inputs

For each doc in {BCBS, EU, US_NPR_2023, US_NPR_2026}:

- `data/dictionary/<DOC>/candidates.jsonl` — Stage A kept candidates with evidence (the only required input).
- `data/dictionary/<DOC>/candidates_dropped.jsonl` — Stage A drops; do not re-promote without strong reason.
- `data/parsed/<DOC>/<scope>.jsonl` and `data/enriched/<DOC>/<scope>.jsonl` — optional context for ambiguous cases.

Schemas live in `ingestion-pipeline/libs/frtb_align/src/frtb_align/common/schema.py`:
`Candidate`, `DictionaryTerm`, `SourceQuote`, `RejectedCandidate`, `TermsIndex`, `TermCategory`, `ReviewStatus`.

## Output contract

Per-doc, atomic write:

- `data/dictionary/<DOC>/terms.jsonl` — one `DictionaryTerm` per line.
- `data/dictionary/<DOC>/rejected.jsonl` — one `RejectedCandidate` per line (required, may be empty file).
- `data/dictionary/<DOC>/terms_index.json` — single `TermsIndex` object.

Hard rules (the validator enforces all of these; see `ingestion-pipeline/libs/frtb_align/scripts/validate_dictionary_terms.py`):

1. **Verbatim citation.** Every `DictionaryTerm.source_quotes[i].quote` must appear character-for-character inside one of the cited candidate's `CandidateEvidence` rows (concatenation of `context_before + context_match + context_after`). No paraphrasing in quotes.
2. **At least one quote per term.** `source_quotes` is never empty.
3. **No silent drops.** For each `candidate_id` in `candidates.jsonl`, it must either appear in some term's `source_candidate_ids` OR appear as a `RejectedCandidate.candidate_id`. The union of the two must equal the full candidate set exactly.
4. **Stable, unique `term_id`.** Hash of `f"{canonical_term.lower()}|{category.value}"` SHA256, first 16 hex chars. Same term in two consecutive runs gets the same id.
5. **`stage_version`** = `"dictionary.llm.v1"` (pinned by the schema).
6. **`terms_index.terms_total`** equals the line count of `terms.jsonl`.

## Procedure

### 1. Plan the run

Identify the target doc(s). Default order is BCBS → EU → US_NPR_2023 → US_NPR_2026 (smallest to largest) so cross-doc canonical terms tend to land first. Process one doc per agent session.

Read `candidates.jsonl` for the target doc. Note total count and breakdown by `candidate_type`.

### 2. Batch and triage

Process candidates in batches of ~30. Within each batch, sort by `candidate_type` priority (`acronym`, `defined_term`, `keyword`, `noun_phrase`) and then alphabetically by `surface` so the run is deterministic per input.

For each candidate, decide one of:

- **Promote** as a new term.
- **Merge** into an existing in-run term (acronym + expansion, plural/singular variant, abbreviation, equivalent legal phrasing). Record the candidate id in the existing term's `source_candidate_ids`. Pull at least one verbatim quote from the new candidate's evidence into `source_quotes`.
- **Reject** with a short machine-readable `reason`. Allowed reasons:
  - `not_a_term` — generic phrase, sentence fragment, or non-noun.
  - `credit_rating` — e.g. `AA`, `BBB-`.
  - `numeric_or_table_label` — table cell or numeric formula label.
  - `proper_noun_authority` — agency / regulator name without standalone definition.
  - `procedural_phrase` — administrative language, e.g. "Effective Date".
  - `ambiguous` — surface real but no usable evidence to define it.
  - `duplicate_of:<term_id>` — same concept as an already-promoted term; cite the term_id.

A rejection is a deliberate decision, not an oversight. The validator confirms every candidate ends up in exactly one place.

### 3. Define and categorize

For each promoted term:

- **`canonical_term`** — preferred English surface, expanded for acronyms (e.g. `Expected Shortfall`, not `ES`). Title Case for proper terms, lowercase otherwise.
- **`aliases`** — known surfaces actually attested in the source corpus (acronyms, plural/singular variants, hyphenation variants). Do not invent aliases.
- **`definition`** — one to three sentences, grounded in the cited quotes. Do not import outside knowledge; if the corpus is too thin for a defensible definition, set `review_status: needs_review` and write the most accurate definition the quotes support.
- **`category`** — one of:
  - `metric` — quantitative output (e.g. Expected Shortfall, Default Risk Charge).
  - `methodology` — named approach (e.g. Standardised Approach, Internal Models Approach).
  - `legal_entity` — agencies, supervisory bodies, banking organizations as defined in the rule.
  - `risk_factor` — modeled inputs (e.g. Risk Free Rate, equity spot, FX pair).
  - `risk_class` — top-level risk taxonomy buckets (e.g. GIRR, CSR, Equity, Commodity, FX).
  - `instrument` — financial instrument types treated as terms in the rule.
  - `regulatory_construct` — defined procedural / framework constructs (e.g. Trading Desk, Modellable Risk Factor, Profit and Loss Attribution).
- **`docs`** — `[<DOC>]` for a single-doc term. The merge step in Phase 4 will union across docs.
- **`confidence`** — float in `[0, 1]`. Suggested calibration:
  - `>= 0.9` — multiple corroborating quotes, unambiguous definition, well-known FRTB term.
  - `0.7–0.9` — clear single-source evidence, conventional category.
  - `0.5–0.7` — definition is partly inferred from context.
  - `< 0.5` — set `review_status: needs_review` instead of promoting at low confidence.
- **`review_status`** — `auto` for confident rows, `needs_review` when human judgment is required.

### 4. Write and validate

After each batch, append to the in-progress per-doc output **files inside a scratch directory** (`data/dictionary/<DOC>/.in_progress/`) using JSON Lines, one row per line, UTF-8, trailing newline.

When the doc is complete:

1. Sort `terms.jsonl` by `canonical_term` lowercase, then `category` — determinism aid.
2. Sort `rejected.jsonl` by `candidate_id` — determinism aid.
3. Build `terms_index.json` with `by_category`, `by_review_status` counts, `source_hashes` (SHA256 of input `candidates.jsonl`), `terms_total`, `generated_at` (UTC ISO8601), and a single `TermsRun` entry recording `candidates_processed`, `terms_added`, `terms_merged`, `rejected`, `agent: "frtb-pipeline-orchestrator"`, `model: "<current model id>"`.
4. Run the validator: `uv run --project ingestion-pipeline/libs/frtb_align python ingestion-pipeline/libs/frtb_align/scripts/validate_dictionary_terms.py --doc <DOC>` against the scratch directory. (Pass `--dir data/dictionary/<DOC>/.in_progress/..` if needed; the script accepts any directory laid out as `<dir>/<DOC>/...`.)
5. If validation fails, fix the offending row(s) in scratch, re-run.
6. On clean validation, **atomically rename** the scratch directory's files over the final paths. Never leave a half-written `terms.jsonl` in the final location.
7. Report final counts to the user.

### 5. Repeat per doc

Repeat steps 1–4 for each remaining doc. Each per-doc run is independent; failures or restarts do not affect already-completed docs.

## Merge contract across runs (idempotency)

If `terms.jsonl` already exists for a doc, re-running this skill should:

- Reuse `term_id` for terms whose `canonical_term` + `category` are unchanged.
- Append a new `TermsRun` entry to `terms_index.runs` rather than replacing the prior one.
- Treat the previous output's terms as authoritative for canonical naming; only update `aliases`, `source_candidate_ids`, `source_quotes`, `definition`, or `confidence` with a clear reason in the IR.

Re-extraction from scratch is allowed when Stage A has materially changed (different `source_hashes` in `candidates_index.json`); in that case start a new `TermsRun` and overwrite.

## Anti-patterns

- **Do not** invent aliases or definitions that have no evidence in the cited candidates.
- **Do not** promote credit ratings, table headers, or generic sentence fragments. Reject explicitly.
- **Do not** merge BCBS and US/EU concepts when the rule text shows they are scoped differently. Keep separate terms with `needs_review` if uncertain.
- **Do not** silently drop a candidate; the validator will fail and the run must be redone.
- **Do not** rewrite Stage A candidates or the triage code from this skill.
- **Do not** promote a term that is only mentioned inside another candidate's surface (e.g. promoting `CVA` from a candidate whose surface is `the term CVA in this document`). A term may only be promoted from a candidate whose surface IS that term or one of its attested aliases. If the term is real but absent from the candidate set, that is a Stage A gap to log, not a Stage B promotion path.

## Reporting

After each successful doc, print:

```
<DOC>: terms_added=<N>, terms_merged=<M>, rejected=<R>, needs_review=<K>
```

When all requested docs are complete, summarize the totals and call out any `needs_review` rows that the user should triage.
