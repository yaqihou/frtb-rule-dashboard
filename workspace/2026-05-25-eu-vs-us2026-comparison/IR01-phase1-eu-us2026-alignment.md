# IR01 — Phase 1 Checkpoint: EU ↔ US_NPR_2026 lexical alignment

- Status: Complete, awaiting approval to start Phase 2
- Sprint: `workspace/2026-05-25-eu-vs-us2026-comparison/`
- IP reference: `IP01-eu-vs-us2026-comparison.md` § Phase 1

## What was built

Phase 1 was minimal: the existing `frtb_align.align` CLI already supports arbitrary `--anchor-doc` / `--target-doc` pairings, so no Python changes were needed. Only Makefile wiring was added.

Changes:

- `Makefile` — added a new `.PHONY` target `align-eu-us2026` that invokes the CLI twice to produce both alignment directions.

Generated artifacts:

- `data/alignments/EU_vs_US_NPR_2026.jsonl` — 3,739 rows, 2.1 MB
- `data/alignments/US_NPR_2026_vs_EU.jsonl` — 5,299 rows, 3.1 MB
- `data/alignments/EU_index.json`, `data/alignments/US_NPR_2026_index.json` — per-anchor-doc manifests

## Spot check (EU → US_NPR_2026, top rank=1 matches)

| Relation | Score | EU anchor | US 2026 candidate |
|---|---|---|---|
| equivalent | 178.33 | `EU:Article.325:p7` (approaches for market risk) | `US_NPR_2026:§__.202:p200` |
| partial | 127.41 | `EU:Article.325aa:p5` | `US_NPR_2026:§__.210:p53` |
| equivalent | 120.22 | `EU:Article.325l:p8` (curvature) | `US_NPR_2026:§__.208:p7` (SBM) |
| equivalent | 110.76 | `EU:Article.325q:p3` (commodity buckets) | `US_NPR_2026:§__.208:p47` |
| equivalent | 105.81 | `EU:Article.325s:p3` (DRC) | `US_NPR_2026:§__.211:p7` (DRC) |

Sensible top-pair pairings: scope → §__.202, curvature/commodity SBM → §__.208, DRC → §__.211. These mirror the BCBS-pivoted alignments already in the repo.

## Relation distribution (EU → US 2026)

- `partial`: 1,893
- `related`: 998
- `unmatched_candidate`: 499 (US 2026 nodes with no positive EU lexical match — expected; includes administrative/scope content unique to the US rule)
- `equivalent`: 342
- `no_match`: 7

## Acceptance criteria check

| Criterion | Status |
|---|---|
| `make align-eu-us2026` produces both files | ✅ |
| Every row validates against `AlignmentRecord` Pydantic model | ✅ (covered by existing `tests/test_pipeline_outputs.py::test_generated_alignment_outputs_validate`, which globs `data/alignments/*.jsonl`) |
| `make lint` passes | ✅ `ruff` + `mypy` clean |
| `make test` passes | ✅ 54 passed |
| Manual spot-check of 5 anchor pairs | ✅ (table above) |

## Deviations from plan

- IP01 mentioned possibly editing `src/frtb_align/align/run.py` and `config/pipeline.yaml`; neither was needed because the CLI is already generic. Recording the deviation here per the workflow policy. Net effect: smaller diff than planned.
- IP01 mentioned adding a dedicated align test; the existing globbing test in `tests/test_pipeline_outputs.py` already covers the new files. Not adding a duplicate. If we want explicit coverage of the EU/US_NPR_2026 pair specifically (e.g. asserting top-1 sanity), that can be a small addition in Phase 4 when the regeneration driver is wired.

## Diff summary

```
$ git diff --stat
 Makefile                                                    | 9 ++++++++-
 1 file changed, 8 insertions(+), 1 deletion(-)

$ git status (untracked)
 data/alignments/EU_index.json
 data/alignments/EU_vs_US_NPR_2026.jsonl
 data/alignments/US_NPR_2026_index.json
 data/alignments/US_NPR_2026_vs_EU.jsonl
 workspace/2026-05-25-eu-vs-us2026-comparison/
```

## Ready for Phase 2

Phase 2 will introduce `src/frtb_align/compare/` (card schema, cluster taxonomy registry, context bundler) and the `frtb-comparison-writer` OpenCode skill + agent. No code from Phase 2 has been started; awaiting approval.
