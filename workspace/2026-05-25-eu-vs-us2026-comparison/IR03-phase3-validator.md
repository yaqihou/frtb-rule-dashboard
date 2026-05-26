# IR03 — Phase 3 Checkpoint: validator (sentence-recall v1)

- Status: Complete, awaiting approval to start Phase 4
- Sprint: `workspace/2026-05-25-eu-vs-us2026-comparison/`
- IP reference: `IP01-eu-vs-us2026-comparison.md` § Phase 3
- Driving decision: v1 grounding is a single deterministic token metric (no embeddings; `sentence-transformers` does **not** enter the dependency tree). The metric was originally specified as **Jaccard** in DR01; it was corrected to **sentence-recall** during Phase 4 (see `IR04`) after the symmetric formulation was shown to drive scores to ~0 on realistic anchor sizes. Threshold (0.7) and exit-code contract are unchanged.

## What was built

### Python package — `src/frtb_align/validate/`

- `__init__.py` — package docstring, enumerates the four violation codes.
- `schema.py` — `Violation` and `ValidationReport` Pydantic models. `ViolationCode` is a `Literal` so misspellings fail at type-check / write time.
- `text_utils.py` — pure-stdlib helpers:
  - `normalise_for_quote_match` — NFKC + lowercase + ASCII-fold curly quotes/dashes + whitespace collapse.
  - `content_tokens` — letters/digits/section-marker tokens, stopwords removed, pure numbers dropped.
  - `jaccard` — set Jaccard (retained, no longer used by the grounding check; kept for diagnostics / future calibration work).
  - `sentence_recall` — asymmetric `|sentence ∩ anchor| / |sentence|`; the actual grounding metric (added during Phase 4 correction).
  - `split_sentences` — `.!?` followed by whitespace + capital/quote/`§`.
  - `is_absence_claim` — closed-list pattern match (20 phrases incl. "no equivalent", "does not", "is silent", "lacks").
  - `extract_quotes` — ASCII double-quote spans.
- `run.py` — validator core:
  - `ParsedIndex.from_jsonl` loads parsed nodes keyed by `node_id`.
  - `load_parsed_indexes(parsed_dir)` loads both sides; raises `FileNotFoundError` (→ CLI exit 2) if a side is missing.
  - `validate_card(card, indexes, threshold=0.7)` runs all four checks in order, returns a list of `Violation`s.
  - `validate_cards(cards, ...)` partitions into valid/failed and emits a `ValidationReport`.
- `__main__.py` — Click CLI:
  - `uv run python -m frtb_align.validate --report eu_vs_us2026 [--cards ...] [--threshold 0.7]`
  - Falls back from `reports/<r>/cards.jsonl` to `reports/<r>/.in_progress/cards.jsonl` when the final file does not exist (matches the writer SKILL's scratch protocol).
  - Writes `cards.valid.jsonl`, `cards.failed.jsonl`, `report.json`.
  - Exit codes: `0` clean, `1` violations, `2` infrastructure (missing parsed corpus, schema-invalid card, missing cards file).
  - Console summary lists violation codes grouped per failing card for quick triage.

### Makefile

```
REPORT ?= eu_vs_us2026
validate-comparison:
	uv run python -m frtb_align.validate --report $(REPORT)
```

Added to `.PHONY`. `make validate-comparison` smoke run currently exits 2 with "no cards file found" — expected until Phase 4 wires the writer agent.

### Tests — `tests/test_validate_phase3.py` (16 new tests, all passing)

| Class | Coverage |
|---|---|
| `TestTextUtils` | content_tokens stopword/number behaviour, Jaccard arithmetic, sentence splitter, absence pattern matcher |
| `TestValidatorViolations` | happy path; `stale_anchor` missing-node + hash-mismatch (both sides); `unverified_quote` in `summary_eu` and routing rule for `differences` (union of sides); `unsupported_claim` below threshold and zero-anchors edge case; `missing_absence_evidence`; `absence_evidence` supplied passes the absence check |
| `TestValidateCardsAggregate` | `validate_cards` correctly partitions valid vs failed and totals match |
| `TestParsedIndexLoader` | round-trip load via tmp JSONL files; missing-corpus raises `FileNotFoundError` |

Every violation code is exercised by at least one positive-failure test plus a negative test that should not trip.

### Skill + DR updates

- `workspace/2026-05-25-eu-vs-us2026-comparison/DR01-comparison-and-validation-design.md`:
  - Validation rules §3 now states "v1 is Jaccard-only" and notes embedding work is deferred.
  - Trade-off entries about `sentence-transformers` and the 0.85 threshold updated to reflect the deferral.
- `.agents/skills/frtb-comparison-writer/SKILL.md` rule 3 rewritten: Jaccard-only, no embedding fallback, paraphrase advice updated.

## Acceptance criteria check

| Criterion | Status |
|---|---|
| Validator package with 4 checks | ✅ `stale_anchor`, `unverified_quote`, `unsupported_claim`, `missing_absence_evidence` |
| `make validate-comparison REPORT=<id>` target | ✅ defaults to `eu_vs_us2026`; smoke run exits 2 cleanly when no cards exist |
| Unit tests covering each violation code | ✅ 16 tests, every code has at least one trip + one no-trip case |
| No silent passes on missing infrastructure | ✅ missing parsed corpus / cards file / schema-invalid row → exit 2 with explicit error |
| `make lint` clean | ✅ ruff: all checks passed; mypy (common + parse scope): no issues |
| `make test` green | ✅ 75 passed (was 59 → +16) |

## Deviations from plan

- **No `sentence-transformers` extra**: per the Phase 3 question, v1 is Jaccard-only. DR01 updated. The validator is structured so adding an embedding fallback later is additive (one new helper + an `OR` condition in `_check_sentence_grounding`) without changing the violation contract.
- **mypy scope unchanged**: `make lint` continues to type-check `src/frtb_align/common` and `src/frtb_align/parse` only. The new `validate/` package was not added to the strict mypy scope to keep this phase narrow; opening that up is a separate decision and is now logged here.
- **Per-side absence-evidence routing**: DR01 suggested checking which side the absence claim is about and requiring evidence specifically for that side. Implementation chose a looser rule: any non-empty `absence_evidence` passes. Rationale: the writer SKILL already requires the agent to record the affected side, and a stricter check needs natural-language parsing of "EU has X, US does not" which is brittle. Logging here so it can be tightened in Phase 5 calibration if false-positive rates warrant it.

## Diff summary (Phase 3 only)

```
M  Makefile                                        # +REPORT var, +validate-comparison target
M  .agents/skills/frtb-comparison-writer/SKILL.md  # rule 3 v1 Jaccard-only
M  workspace/.../DR01-comparison-and-validation-design.md
?? src/frtb_align/validate/__init__.py
?? src/frtb_align/validate/schema.py
?? src/frtb_align/validate/text_utils.py
?? src/frtb_align/validate/run.py
?? src/frtb_align/validate/__main__.py
?? tests/test_validate_phase3.py
?? workspace/2026-05-25-eu-vs-us2026-comparison/IR03-phase3-validator.md
```

## Ready for Phase 4

Phase 4 wires the writer agent through the orchestrator:

1. Invoke `frtb-comparison-writer` agent on the 17 cluster bundles.
2. Run `make validate-comparison`.
3. If failures and iteration < 3, re-emit `cards.failed.jsonl` as targeted re-write prompts.
4. After ≤3 iterations, either land `reports/eu_vs_us2026/cards.jsonl` clean, or fail loudly with the remaining violations.

The orchestration driver itself can live in either `scripts/compare_eu_us2026.py` (shell-style) or `src/frtb_align/compare/run.py` (package-style, mirrors `parse/run.py`). No code started; awaiting approval on Phase 4 scope and the driver location.
