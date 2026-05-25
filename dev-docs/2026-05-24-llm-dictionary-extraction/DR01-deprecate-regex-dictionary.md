# DR01 — Deprecate the regex-based dictionary stage

- Status: Accepted
- Date: 2026-05-24
- Sprint: 2026-05-24-llm-dictionary-extraction

## Context

The current dictionary stage (`src/frtb_align/dictionary/run.py`, version `dictionary.heuristic.v1`) mines candidate terms from enriched JSONL with a single capitalization-anchored regex and a tiny stopword set. Inspection of `data/dictionary/terms.jsonl` (5,043 rows) reveals four dominant failure modes:

1. **Greedy regex absorbs function words.** `\b[A-Z][A-Za-z]+(?:\s+[A-Z]?[A-Za-z]+){0,4}\b` makes the trailing token's leading capital optional, so matches drag in `of`, `the`, `to`, `as`, `that`, `have`, `been`. Examples: `Acls That Have Been Fully`, `Adjustments To Rtpl Or Hpl`, `Actp For The Purposes Of`.
2. **Heading bleed.** Candidates are mined from `node.heading + text_summary`. The section heading `VIII. Administrative Law Matters` propagates through hundreds of `commentary:*` paragraphs and spawns ~50+ distinct `Administrative Law Matters …` "terms".
3. **No evidence floor.** A single `occurrence_count=1` match in one commentary paragraph is enough to produce a term row. Most noise lives here.
4. **No semantic validation.** Real glossary entries (`AACL`, `ABCP`, `ACTP`, `RTPL`) survive but carry empty `definitions` and sit next to fragments like `Accordingly` and `Additionally`. There is no signal to separate the two.

The stage's downstream consumers are:

- `make report` (HTML run report) — surfaces aggregate counts only.
- Manual inspection during alignment work.
- `tests/` — covered by output-existence checks rather than content assertions.

No production code depends on `terms.jsonl` row content. The cost of removal is low; the cost of keeping a broken artifact alongside a new one is reviewer confusion.

## Options considered

| Option | Pros | Cons |
|---|---|---|
| **A. Delete the regex stage and outputs entirely** | Clean slate; no risk of stale artifacts being mistaken for current state; smaller `make` surface. | Old logic only recoverable via git history. |
| B. Keep regex stage under `dictionary/legacy_regex.py` with `make dictionary-legacy` | Preserves a fallback. | Permanent maintenance overhead for a known-bad artifact; encourages comparing apples to oranges. |
| C. Refactor `run.py` in place | Smaller diff. | Loses the "starting from scratch" framing the user explicitly asked for; makes git diff harder to review because the file is doing two unrelated jobs across the commit boundary. |

## Decision

**Option A.** Delete the regex-based dictionary stage and its outputs:

- Remove `src/frtb_align/dictionary/run.py` (the entire current implementation).
- Remove the `dictionary` CLI registration from `pyproject.toml` and the `make dictionary` Make target in its current form. Both names will be reused by the new pipeline (see DR02).
- Remove generated artifacts `data/dictionary/terms.jsonl` and `data/dictionary/index.json`.
- Remove the `DictionaryTerm` Pydantic model from `src/frtb_align/common/schema.py` if no longer referenced after the new schema lands in DR02. (Defer the actual removal to Phase 1 of IP01 so that schema replacement and stage replacement land in the same commit.)
- Remove or replace any tests that assert against `data/dictionary/` contents (none currently assert on row shape; existence-only checks will be updated to point at the new triage output).

The git history retains the old implementation for reference.

## Trade-offs accepted

- Until the new stage's Phase 1 ships, `make dictionary` will be absent from the pipeline. The report stage and any docs that mention dictionary output get updated in the same commit to avoid a broken intermediate state.
- The `dictionary.heuristic.v1` `stage_version` string is retired; the new stage introduces its own version namespace.

## Follow-ups

- DR02 specifies the replacement architecture.
- IP01 sequences the removal and the replacement so the repo never has both stages live simultaneously.
