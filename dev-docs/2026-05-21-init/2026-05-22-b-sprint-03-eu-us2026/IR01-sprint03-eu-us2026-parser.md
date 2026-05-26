# IR01 - Sprint 03 EU CRR and US NPR 2026 Parser

## Built

- Added `EU` parsing via `src/frtb_align/parse/adapters/eurlex.py`.
- Added `US_NPR_2026` config and dispatch through the existing Federal Register adapter.
- Extended Federal Register parsing for the 2026 flat common-rule layout where Subpart F sections are heading-delimited under `SUPLINF`.
- Added Federal Register HTML formula asset joining for `US_NPR_2026` image `GID` values.
- Added generic HTML table parsing support for future EU `tbl-norm` tables.
- Added regression tests for EU article filtering, US NPR 2026 flat sections and formula assets, and the AMDPAR `Revision` source typo.

## Outputs

- `make parse DOC=EU`: `{'market-risk': 648}`.
- `make parse DOC=US_NPR_2026`: `{'commentary': 3200, 'cva': 297, 'market-risk': 1012, 'other': 97}`.
- US NPR 2026 formula asset resolution: `104/104` formulas resolved.

## Deviations

- EU Article 362-377 IDs are in the intended scope but absent from the current consolidated HTML source; no synthetic missing-article nodes were emitted.
- The source AMDPAR text `Revision the definition...` is treated as a typo for `revise` rather than failing the entire 2026 parse.

## Gate

- Implementation phase is complete and ready for approval before starting the next sprint phase.
