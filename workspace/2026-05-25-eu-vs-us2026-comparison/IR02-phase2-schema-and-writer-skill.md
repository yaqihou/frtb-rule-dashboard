# IR02 — Phase 2 Checkpoint: card schema, taxonomy, context bundler, writer skill + agent

- Status: Complete, awaiting approval to start Phase 3
- Sprint: `workspace/2026-05-25-eu-vs-us2026-comparison/`
- IP reference: `IP01-eu-vs-us2026-comparison.md` § Phase 2

## What was built

### Python package — `src/frtb_align/compare/`

- `__init__.py` — package docstring + intent (pure-Python, no LLM).
- `schema.py` — Pydantic models: `ComparisonCard`, `AnchorRef`, `Provenance`, `AbsenceEvidence`, `SectionPair` (for the appendix). `method` is pinned to `compare.eu_us2026.v1`.
- `taxonomy.py` — 17-cluster registry with `cluster_id`, name, `bcbs_anchor`, `keywords`, `eu_seed_articles`, `us2026_seed_sections`, `notes`. Seeds were chosen against the actual heading_labels in the parsed corpora (105 EU articles, 17 US §__.x sections).
- `context.py` — deterministic context bundler:
  - Seed selection from `heading_label` (sections + descendant paragraphs via parent links).
  - Keyword fallback over enriched `keywords` + parsed heading/text.
  - One-hop graph expansion via Layer A alignments (rank ≤ 3, excluding `no_match` / `unmatched_candidate`).
  - Per-side cap of 30 nodes, max 60 alignment rows per direction, stable ordering, content-hashed bundle.
- `__main__.py` — `compare context --cluster <id>` / `--all` / `--stdout` and `compare list-clusters`.

### Tests — `tests/test_compare_phase2.py` (5 new tests)

- Registry well-formed (≥15 unique clusters, names present).
- `get_cluster` raises `KeyError` on unknown id.
- `ComparisonCard` JSON round-trip.
- All 17 clusters produce deterministic bundles (bundle hash stable across rebuilds).
- `sbm-delta` bundle has non-empty EU and US 2026 evidence plus internally consistent alignment rows (every anchor / candidate in the alignment rows is present in the bundle's selected nodes).

### Skill + agent (agent-driven writer)

- `.agents/skills/frtb-comparison-writer/SKILL.md` — full procedure: inputs, output contract, hard rules (anchor existence, verbatim quotes, sentence grounding, absence symmetry, hashing), scratch-and-rename write protocol, validator invocation, anti-patterns.
- `.opencode/agent/frtb-comparison-writer.md` — role, scope, operating rules, "stay agent-driven" guard, reporting format. Mirrors the `frtb-dictionary-extractor` agent pattern.
- `.opencode/skills/frtb-comparison-writer` — symlink installed via the updated `scripts/install_opencode_links.sh` (`make install-opencode-links` now manages both skills idempotently).

## Walk-through: `sbm-delta`

End-to-end manual walk required by acceptance criterion #3.

```
$ uv run python -m frtb_align.compare context --cluster sbm-delta
wrote 1 bundle(s):
  data/compare/eu_vs_us2026/context/sbm-delta.json
```

Bundle contents:

- `cluster.cluster_id`: `sbm-delta`
- `bundle_hash`: `sha256:6704770a…51cdd` (stable across rebuilds — verified by `test_build_bundle_for_each_cluster_is_deterministic_and_non_empty`)
- `eu_nodes`: 30 (capped). First three are sections `Article 325ae` (GIRR risk weights), `325af` (intra-bucket correlations), `325ag` (cross-bucket correlations) — the right seeds for delta SBM.
- `us2026_nodes`: 30 (capped). Sections `§__.206`, `§__.207`, `§__.208` lead.
- `alignments_eu_to_us`: 3 rows surviving the bundle's node-membership filter. Top row: `EU:Article.325h` → `US_NPR_2026:§__.207` (partial, score 60.46) — aggregation across risk classes mapped to the US SBM calculation section. Plausible.
- `alignments_us_to_eu`: 25 rows.

All anchor / candidate node_ids in the alignment rows are present in the bundle's `eu_nodes` / `us2026_nodes` — the test enforces this invariant.

## Acceptance criteria check

| Criterion | Status |
|---|---|
| Schema lives in `src/frtb_align/compare/schema.py` with round-trip tests | ✅ `test_card_roundtrip` |
| Context bundles for all 17 clusters can be produced deterministically by `uv run python -m frtb_align.compare context --cluster <id>` | ✅ `make context --all` wrote 17 files; `test_build_bundle_for_each_cluster_is_deterministic_and_non_empty` exercises all of them and verifies bundle hash stability across rebuilds |
| Skill markdown + agent committed | ✅ `.agents/skills/frtb-comparison-writer/SKILL.md` + `.opencode/agent/frtb-comparison-writer.md` |
| `make install-opencode-links` updated | ✅ `frtb-comparison-writer` added to `LINKS`; rerun is idempotent (`ok` for dictionary, `new` for comparison) |
| Example cluster walked end-to-end manually | ✅ `sbm-delta` above |

Build health:

- `make lint`: ✅ `ruff` + `mypy` clean.
- `make test`: ✅ 59 passed (was 54 → +5 new in `test_compare_phase2.py`).

## Deviations from plan

- IP said the IP listed 15 clusters; the registry has 17 because two "misc-*-only" catch-all buckets were added during implementation per DR01's note ("Cluster taxonomy anchored to BCBS MAR may need a 'miscellaneous' bucket for EU-only or US-only content"). Decision is recorded in DR01 and now realised; logging here per workflow.
- The Phase 2 IP mentioned per-cluster output going to `data/compare/eu_vs_us2026/cards/<cluster>.jsonl` and a merged `reports/eu_vs_us2026/cards.jsonl`. Phase 2 only produces context bundles (input to the writer); cards are Phase 4 work and the skill describes the eventual write protocol. No code drift, just clarifying the phase boundary.
- The bundle path is `data/compare/eu_vs_us2026/context/<cluster_id>.json` (singular per cluster, indented JSON) rather than JSONL — bundles are read whole by the writer, so a single pretty-printed JSON file per cluster is more practical and was used by the validator-friendly hash. Logging here in case Phase 4 wants to change it.

## Diff summary

```
$ git status --short (sprint-scoped subset)
 M  Makefile                              # untouched in P2; from P1
 M  scripts/install_opencode_links.sh     # +1 line (LINKS entry)
?? .agents/skills/frtb-comparison-writer/
?? .opencode/agent/frtb-comparison-writer.md
?? .opencode/skills/frtb-comparison-writer            # symlink
?? src/frtb_align/compare/
?? tests/test_compare_phase2.py
?? data/compare/eu_vs_us2026/context/                 # 17 generated bundle files
?? workspace/2026-05-25-eu-vs-us2026-comparison/IR02-*
```

Pre-existing unrelated dirty paths (BCBS alignments, semantic enrichment side-cars, reports, prior sprint folders) are not part of this phase and have been left alone.

## Ready for Phase 3

Phase 3 introduces the `validate` stage: anchor existence + freshness, verbatim quote, sentence grounding (Jaccard ≥ 0.7 OR embedding cosine ≥ 0.85), and absence-claim symmetry. It adds `sentence-transformers` as an optional `[validate]` extra and a `make validate-comparison REPORT=eu_vs_us2026` target. No Phase 3 code has been started; awaiting approval.
