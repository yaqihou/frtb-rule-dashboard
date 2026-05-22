# VR01 - Sprint 01 BCBS Parser Validation

## Commands

- `make parse DOC=BCBS`: pass, emitted `{'cva': 92, 'market-risk': 457, 'other': 105}` in under 1 second.
- `make test`: pass, 5 tests.
- `make lint`: pass, `ruff` and `mypy --strict` for `common` and `parse`.

## Acceptance Notes

- Full BCBS node count is 654 across all scopes, matching the audited baseline.
- `market-risk.jsonl` has 457 nodes because deferred chapters are intentionally routed to `cva.jsonl` and `other.jsonl`.
- Deep-link URLs are emitted with `inforce=20230101`, `published=20200327`, and raw paragraph anchors.
- Four golden fixtures match snapshots.
- Generated JSONL nodes and `index.json` validate through the Pydantic schemas.

## Known Limitations

- Browser-level URL click verification remains a manual smoke check.
- Full-source footnote body text is unavailable in the saved HTML and therefore cannot be hydrated without a separate footnote source.
