# IR01 - Sprint 01 BCBS Parser Checkpoint

## Scope Completed

- Bootstrapped `uv` package `frtb-align` with Makefile, config, CI, and source layout.
- Implemented common schema, anchor normalization, hashing, JSONL IO, logging, BCBS table parsing, BCBS parser adapter, and parse CLI.
- Added BCBS golden fixture slices for terminology, table, formula, and footnote cases.
- Generated parsed outputs under `data/parsed/BCBS/` and source manifest at `reference/MANIFEST.json`.

## Deviations

- The BCBS corpus contains 654 top-level `basel_paragraph` nodes total. Per the scope split in the plan, Sprint 01 routes MAR40, MAR50, and MAR90 out of `market-risk`; therefore `market-risk.jsonl` has 457 nodes, while total BCBS parsed nodes remain 654.
- Formula source markup in the saved BCBS HTML is mostly SVG image markup with `bcbsformula` classes, not MathML blocks. The parser preserves the raw formula HTML and labels BCBS formulas as `format="mathml"` to keep the Sprint 01 schema contract stable.
- Footnote targets are not embedded in the saved BCBS HTML for the full source, so full-run footnote records preserve marker and href, with `text=null`. Fixture coverage verifies footnote text resolution when targets are present.

## Gate Status

- Ready for Vimacs review before Sprint 02.
- Open question Q3 remains: confirm whether Claude drafts `config/structural_map.yaml` and Vimacs reviews it before Sprint 05 consumes it.
