# IP01 - Sprint 02 Federal Register Parser

## Scope

- Add `US_NPR_2023` support to `make parse`.
- Parse Federal Register XML from `reference/US-NPR-2023-19200.xml`.
- Emit commentary, market-risk, CVA, and other parsed JSONL scopes under `data/parsed/US_NPR_2023/`.

## Acceptance

- `make parse DOC=US_NPR_2023` exits 0.
- `market-risk.jsonl` covers common-rule Subpart F `§__.201` through `§__.217`.
- `commentary.jsonl` is non-empty from HD1 preamble sections before Text of Common Rule.
- `other.jsonl` skeleton-parses sections outside the common-rule Subpart F block.
- `GPH/GID` formula placeholders emit `Formula(format="image", gid=...)`.
- Tests, lint, and generated-output validation pass.
