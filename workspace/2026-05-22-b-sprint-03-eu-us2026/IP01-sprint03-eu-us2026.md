# IP01 - Sprint 03 EU CRR and US NPR 2026

## Scope

- Add `EU` parsing from `reference/EU-Rule-575-2013.html` for present FRTB articles.
- Reuse Federal Register parsing for `US_NPR_2026`, including HTML formula image asset joins.
- Keep all parsed outputs on the shared `Node` schema.

## Acceptance

- `make parse DOC=EU` exits 0 and emits in-scope CRR articles only.
- `make parse DOC=US_NPR_2026` exits 0 and resolves at least 95% of formula image paths.
- Generated outputs validate through the shared schema test.
- `make lint` and `make test` pass.

## Source-Data Note

- Current EU consolidated HTML contains Articles 325*, 326-361, then jumps to Article 378; Articles 362-377 are not present in this file.
