# IR04 — Phase 4 Checkpoint: orchestration driver + grounding-metric correction

- Status: Complete, awaiting approval to start Phase 5 (rendering + calibration).
- Sprint: `workspace/2026-05-25-eu-vs-us2026-comparison/`
- IP reference: `IP01-eu-vs-us2026-comparison.md` § Phase 4
- Driving constraint: the driver must be deterministic Python that an operator runs; the N=3 regeneration cap stays in the operator workflow, not in code (DR01 § 5).

## What was built

### Python — `src/frtb_align/compare/run.py`

- `RunResult` dataclass: `outcome ∈ {"clean","violations","no_cards","infrastructure"}`, `exit_code`, `report` (optional `ValidationReport`), `messages`, `log_path`, `hints_path`.
- `run(report, *, parsed_dir, alignments_dir, context_dir, reports_dir, threshold, regenerate_missing)` is the single entry point. Steps:
  1. `check_alignments` — both Layer-A files present under `data/alignments/`; otherwise infrastructure exit.
  2. `ensure_bundles` — verify each cluster's context JSON exists in `data/compare/eu_vs_us2026/context/`; auto-regenerate via `compare.context.build_all_bundles` when `regenerate_missing=True`.
  3. `locate_cards_file` — prefer `reports/<r>/cards.jsonl`, fall back to `reports/<r>/.in_progress/cards.jsonl`. Missing → `no_cards` handoff (exit 2).
  4. `load_cards` — strict Pydantic load; schema failure → infrastructure exit.
  5. `validate_cards` (Phase 3) — produces `ValidationReport`; writes `cards.valid.jsonl`, `cards.failed.jsonl`, `report.json` next to the source.
  6. On clean: if source was the scratch path, `shutil.move` it to canonical `cards.jsonl`.
  7. On violations: `render_rewrite_hints` writes `reports/<r>/rewrite_hints.md` grouping violations by card with codes, sentence snippets, and the SKILL rule each violation maps to.
- `append_log` writes a single line per call to `reports/<r>/run_<UTC stamp>.log`. Tests pin the stamp via `monkeypatch` of `_utcnow_stamp`.
- Module constant `ALIGNMENT_FILES = ("EU_vs_US_NPR_2026.jsonl", "US_NPR_2026_vs_EU.jsonl")`.

### CLI — `src/frtb_align/compare/__main__.py`

- New `run` subcommand alongside `context` / `list-clusters`. Flags mirror `run()` kwargs.
- Renamed module constant `DEFAULT_BUNDLE_DIR` → `CONTEXT_BUNDLE_DIR` here to avoid collision with the like-named constant in `compare.run`.

### Make target

```
make compare-eu-us2026          # REPORT=eu_vs_us2026
```

Smoke run on current repo state (no cards yet) exits 2 with handoff message; verified.

### Tests — `tests/test_compare_phase4_run.py`

13 tests, all green. Coverage matrix:

| Scenario | Outcome | Exit |
| --- | --- | --- |
| Missing Layer-A alignment | infrastructure | 2 |
| Missing bundle, regenerate disabled | infrastructure | 2 |
| Missing bundle, regenerate enabled | (continues) | — |
| No cards file at either path | no_cards | 2 |
| Cards file schema-invalid | infrastructure | 2 |
| Valid cards in canonical path | clean | 0 |
| Valid cards in scratch path → promoted | clean | 0 |
| Cards with each violation code | violations | 1 |
| Mixed pass/fail cards | violations | 1 |
| `rewrite_hints.md` content sanity | — | — |
| Log file written and stamped | — | — |
| `RunResult.messages` populated on each outcome | — | — |
| `ensure_bundles(regenerate_missing=False)` raises | — | — |

Fixtures use an autouse `monkeypatch` of `_utcnow_stamp` and `_setup_minimal_env` to pre-populate parsed/alignments/bundles (bundles as empty-JSON stubs because the driver only checks existence, not contents).

## Deviations from IP01

1. **Grounding metric corrected — Jaccard → sentence-recall.** DR01 § 3 and the writer SKILL specified symmetric Jaccard at threshold 0.7. The first end-to-end run of the Phase 4 driver against synthetic but realistic anchors revealed that Jaccard scores collapsed toward 0 because anchor token-sets dominate sentence token-sets (a 6-token sentence against a 200-token anchor maxes out at `6/200 ≈ 0.03`). The Phase 3 happy-path test had only asserted absence of *other* violation codes, hiding the issue. The metric is now **sentence-recall** = `|sentence_tokens ∩ anchor_tokens| / |sentence_tokens|`, which encodes the intended semantics ("the anchor must cover the sentence's claim vocabulary"). Threshold (0.7), exit-code contract, and violation code `unsupported_claim` are unchanged. Backwards-compatible alias `DEFAULT_JACCARD_THRESHOLD` removed; constant is now `DEFAULT_GROUNDING_THRESHOLD`. Phase 3 test was hardened to assert `validate_card(...) == []` on the happy path. DR01 § 3 and the writer SKILL rule 3 amended; IR03 amended in place with a forward-reference here. Files touched: `src/frtb_align/validate/{__init__.py,run.py,text_utils.py,__main__.py}`, `tests/test_validate_phase3.py`, `Makefile`, `DR01`, `IR03`, `.agents/skills/frtb-comparison-writer/SKILL.md`.

2. **Stale-bundle detection deferred.** The driver auto-creates missing bundles but does not detect bundles that are stale relative to current parsed-hash values. Operator workaround: rerun `python -m frtb_align.compare context --all` after any `make parse`/`make enrich`. Will be re-evaluated in Phase 5 once calibration data shows whether drift produces silent failures.

3. **No CLI shell-out to OpenCode.** Considered and rejected: the driver writes hints + log and exits non-zero so the operator (or a higher-level wrapper) reinvokes the `frtb-comparison-writer` agent. Keeps `frtb_align` free of agent-runtime coupling and keeps the N=3 cap visible.

## Verification

- `make test` → 89 passed.
- `make lint` → ruff clean, mypy clean on `common` + `parse` (validate/ and compare/run.py remain ruff-only by design, unchanged from prior phases).
- `make compare-eu-us2026` → exits 2 with `HANDOFF: no cards file found ...` (expected; cards not yet authored).

## Open items for Phase 5

- Render `market_risk_comparison.{md,html}` + `appendix_section_pairs.md` from validated cards.
- Calibrate the 0.7 sentence-recall threshold against a 10-card gold set; record in VR01 whether the threshold needs adjustment.
- Decide whether to add stale-bundle detection (deviation 2) before or after rendering.
- Write VR01 + RR01, move sprint from `workspace/` to `dev-docs/`.
