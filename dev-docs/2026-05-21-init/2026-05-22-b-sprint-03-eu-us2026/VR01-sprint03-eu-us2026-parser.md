# VR01 - Sprint 03 EU CRR and US NPR 2026 Parser Validation

## Commands

- `make parse DOC=EU`: pass, `{'market-risk': 648}`.
- `make parse DOC=US_NPR_2026`: pass, `{'commentary': 3200, 'cva': 297, 'market-risk': 1012, 'other': 97}`.
- `make lint`: pass, ruff and strict mypy passed.
- `make test`: pass, `12 passed`.

## Coverage

- Generated JSONL outputs validate through the shared Pydantic schema test.
- EU parser tests verify Article 325 through 325bp filtering, numeric Article 326-377 inclusion, and Article 378 exclusion.
- US NPR 2026 tests verify reconstructed `§__.201` and `§__.217` market-risk sections and at least 95% formula image resolution.
- AMDPAR regression test verifies the 2026 source typo maps to the `revise` verb.

## Known Limitations

- EU source currently lacks Article 362-377 content, so parsed EU coverage stops at Article 361 even though the scope filter allows 362-377 when present.
- EU table support is implemented generically but current in-scope EU source inspection found no `tbl-norm` tables in selected articles.
