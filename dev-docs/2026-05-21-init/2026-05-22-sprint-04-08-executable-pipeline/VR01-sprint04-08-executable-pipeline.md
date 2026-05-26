# VR01 - Sprints 04-08 Executable Pipeline Validation

## Commands

- `make enrich DOC=BCBS`: pass.
- `make enrich DOC=US_NPR_2023`: pass.
- `make enrich DOC=EU`: pass.
- `make enrich DOC=US_NPR_2026`: pass.
- `make align`: pass.
- `make dictionary`: pass.
- `make report`: pass.
- `make lint`: pass.
- `make test`: pass, `16 passed`.

## Test Coverage

- Enrichment cache behavior is tested with repeated input.
- Generated enriched outputs validate as `EnrichedNode`.
- Generated alignment outputs validate as `AlignmentRecord`.
- Generated dictionary outputs validate as `DictionaryTerm`.
- Existing parser validations remain green.

## Known Limitations

- Alignment relation labels are lexical candidates, not legal determinations.
- Dictionary terms are heuristic candidates and include noise until reviewed or normalized with a stronger extraction pass.
- `make lint` type-checks `common` and `parse` per the current Makefile; tests exercise the new stages but strict mypy is not yet enabled for `enrich`, `align`, `dictionary`, or `report`.
