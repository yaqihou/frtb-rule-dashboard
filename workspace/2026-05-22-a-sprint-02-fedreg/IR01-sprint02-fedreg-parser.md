# IR01 - Sprint 02 Federal Register Parser Checkpoint

## Scope Completed

- Added `US_NPR_2023` to `config/pipeline.yaml` and parse CLI dispatch.
- Implemented Federal Register URL builder, AMDPAR support check, and XML adapter.
- Parsed preamble `HD1` sections as `commentary` nodes until `Text of Common Rule`.
- Parsed common-rule Subpart F sections into `market-risk` and deferred `cva` scopes.
- Skeleton-parsed non-target `SECTION` blocks into `other`.
- Added fixture coverage for commentary, `EXTRACT` text, `GPH/GID` image formulas, CVA routing, and other routing.

## Deviations

- AMDPAR grammar treats structural instructions such as `In § ...`, `In paragraph ...`, and authority-citation lines as no-op wrappers. It still fails on unsupported substantive verbs outside Add/Revise/Remove/Redesignate.
- Sprint 02 plan called for `market-risk`, `other`, and `commentary`; implementation also writes `cva.jsonl` for `§__.220` through `§__.225` to preserve the existing project-wide deferred-CVA scope policy.
- The published rendered HTML was not on disk for 2023, so the AMDPAR round-trip check is covered by fixture-level `EXTRACT` assembly rather than a live rendered-HTML comparison.

## Gate Status

- Ready for Vimacs review before Sprint 03.
