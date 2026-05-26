# VR01 - Sprint 02 Federal Register Parser Validation

## Commands

- `make parse DOC=US_NPR_2023`: pass, emitted `{'commentary': 1510, 'cva': 272, 'market-risk': 1136, 'other': 117}` in under 1 second.
- `make lint`: pass, `ruff` and strict mypy on `common` and `parse`.
- `make test`: pass, 8 tests.

## Acceptance Notes

- `market-risk.jsonl` covers `§__.201` through `§__.217`.
- `cva.jsonl` covers deferred `§__.220` through `§__.225`.
- `commentary.jsonl` is non-empty and sourced from preamble `HD1` sections.
- `other.jsonl` contains skeleton nodes for non-target rule sections.
- Federal Register URLs are emitted for every node using `#p-N` paragraph fragments when available and section fallback fragments otherwise.
- `GPH/GID` formula placeholders emit `Formula(format="image", gid=...)` with no `image_path` for 2023.
- Generated JSONL and `index.json` validate through the shared Pydantic schema test.

## Known Limitations

- Federal Register paragraph ordinals are approximated by XML text-block order (`P`/`FP`); browser-level fragment verification remains a manual smoke check.
- Footnote hydration is not implemented for FedReg yet; current Sprint 02 nodes preserve prose but not separate footnote bodies.
