# IR05 — Phase 5 Checkpoint: renderer (md + html + appendix)

- Status: Renderer code complete and tested. **Calibration + VR01/RR01 blocked
  pending writer-agent-authored cards** — see "Calibration gate" below.
- Sprint: `workspace/2026-05-25-eu-vs-us2026-comparison/`
- IP reference: `IP01-eu-vs-us2026-comparison.md` § Phase 5

## What was built

### Python — `src/frtb_align/compare/render.py`

Pure-Python, deterministic. No new dependencies (Jinja2 already present).
Public surface:

- `load_cards(cards_path) -> list[ComparisonCard]` — strict Pydantic load.
- `group_by_cluster(cards)` — buckets by registry order, secondary sort by
  `card_id` so re-runs are byte-identical.
- `render_markdown(cards) -> str` — single Markdown document, one `##` per
  cluster, one `###` per card, EU / US NPR 2026 / Differences / Open
  questions / Absence evidence blocks with inline anchor links.
- `render_html(cards) -> str` — self-contained HTML via inline Jinja2 template
  (no Markdown→HTML conversion). Anchor links are real `<a href>`; `<p
  class="body">` preserves whitespace.
- `build_section_pairs(alignment_path, eu_index, us_index, top_k=1) ->
  list[SectionPair]` — projects `data/alignments/EU_vs_US_NPR_2026.jsonl`
  into appendix rows. Drops rows whose anchor or candidate is missing from
  the parsed indexes so the appendix never surfaces a broken link.
- `render_appendix(pairs) -> str` — Markdown table of EU / US / relation /
  score.
- `render_report(report_name, ...) -> RenderResult` — orchestration that
  writes all three artifacts and returns counts + paths.

### CLI — `src/frtb_align/compare/__main__.py`

New `render` subcommand alongside `context` / `list-clusters` / `run`. Flags
mirror `render_report()` kwargs (`--report`, `--reports-dir`, `--parsed-dir`,
`--align-dir`).

### Make target

```
make render-comparison         # REPORT defaults to eu_vs_us2026
```

Smoke test on current repo state exits 1 with `FileNotFoundError: no
validated cards at reports/eu_vs_us2026/cards.jsonl ...` (expected; cards not
yet authored).

### Tests — `tests/test_compare_phase5_render.py`

9 tests, all green. Coverage:

| Scenario | Assertion |
| --- | --- |
| `group_by_cluster` order | Registry order honoured; secondary sort by `card_id` |
| `render_markdown` shape | Headings, anchor links, summaries, open-questions list |
| `render_markdown` skip-empty | Empty clusters omitted; populated cluster heading present |
| `render_html` links | `<a href=...>` for each anchor; `<code>` for card_id |
| `build_section_pairs` filtering | `rank > top_k` dropped; missing-index rows skipped |
| `render_appendix` shape | Table header + one row per pair, score formatted |
| `render_report` end-to-end | All three artifacts written; counts correct |
| `load_cards` round-trip | Validates Pydantic round-trip |
| `render_report` missing cards | Raises `FileNotFoundError` |

### Constant cleanup

Removed the backwards-compatible alias `DEFAULT_JACCARD_THRESHOLD` from
`src/frtb_align/validate/run.py` (the IR04 narrative claimed it was already
removed; this aligns code with doc). Updated
`src/frtb_align/compare/__main__.py` to import `DEFAULT_GROUNDING_THRESHOLD`.

## Deviations from IP01

1. **No Markdown→HTML library.** IP01 § Phase 5 specified "`market_risk_comparison.html` rendered from the Markdown". The renderer instead templates HTML directly from the structured cards via Jinja2. Rationale: avoids pulling in a new dependency (`markdown` or `mistune`), and the HTML can carry richer semantics (real `<a href>`, CSS classes per section) that a Markdown round-trip would flatten. The Markdown artifact is still produced; both formats are first-class.

2. **Calibration deferred to a separate gate.** IP01 listed "calibrate embedding threshold against a 10-card gold set" as Phase 5 scope. Two things have changed since IP01 was written: (a) embeddings were dropped from v1 (DR01 + IR03 deviation), so calibration now targets the `sentence_recall` threshold, and (b) calibration requires real writer-agent-authored cards, which do not yet exist on disk. The renderer is gate-ready; calibration is **blocked on the writer-agent invocation step**, which is human-in-the-loop by design (see DR01 § 5 + IR04 deviation 3).

3. **Appendix limited to top-1 per anchor.** IP01 did not specify a `top_k` for the section-pairing table. Default is 1; CLI does not yet surface a flag. Will raise to top-3 if Phase 5 calibration shows top-1 misses common cross-references.

## Verification

- `make test` → 98 passed (89 prior + 9 new).
- `make lint` → ruff clean, mypy clean.
- `make render-comparison` → exits 1 with the documented "no validated cards"
  message (expected pre-calibration; renderer wiring confirmed).

## Calibration gate (BLOCKED)

The remaining IP01 § Phase 5 work — gold-set calibration of the
`sentence_recall` threshold, VR01, RR01, and the sprint folder move from
`workspace/` to `dev-docs/` — all require the writer agent to have produced
at least a 10-card sample under `reports/eu_vs_us2026/cards.jsonl`. The
operator handoff is:

1. Invoke the `frtb-comparison-writer` OpenCode agent against the 17 context
   bundles in `data/compare/eu_vs_us2026/context/*.json`.
2. Author cards into `reports/eu_vs_us2026/.in_progress/cards.jsonl`.
3. Run `make compare-eu-us2026` (Phase 4 driver) to validate and promote.
4. On clean validation, run `make render-comparison` to produce the three
   artifacts.
5. Hand a 10-card gold set back for threshold calibration → VR01.

Holding the sprint at this gate. Phase 5 code is complete; the data side
needs the agent loop the sprint was designed around.

## Open items for after calibration

- VR01: gold-set calibration result + any threshold adjustment; final
  validator output on the full card set; known limitations.
- RR01: outcomes, the three IR-logged deviations, and follow-ups (notably:
  promote validator to a generic `compare` stage for BCBS↔others; add
  stale-bundle detection from IR04 deviation 2; consider top-3 appendix).
- Sprint move: `workspace/2026-05-25-eu-vs-us2026-comparison/` → `dev-docs/`.
