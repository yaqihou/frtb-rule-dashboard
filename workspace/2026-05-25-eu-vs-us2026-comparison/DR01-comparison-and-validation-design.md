# DR01 — EU vs US NPR 2026 Market Risk Comparison + Traceability Validation

- Status: Proposed
- Date: 2026-05-25
- Sprint: `workspace/2026-05-25-eu-vs-us2026-comparison/`

## Context

The pipeline currently produces:

- Parsed market-risk corpora for EU (`data/parsed/EU/market-risk.jsonl`, 648 nodes) and US NPR 2026 (`data/parsed/US_NPR_2026/market-risk.jsonl`, 1012 nodes), each with paragraph-level `source.anchor` and deep-link `source.url`.
- Enriched side-cars per doc (`data/enriched/<doc>/market-risk.jsonl`) with keywords / obligations / definitions.
- BM25 alignments **only** through BCBS as the pivot: `data/alignments/BCBS_vs_EU.jsonl` and `data/alignments/BCBS_vs_US_NPR_2026.jsonl`. There is no direct EU↔US_NPR_2026 alignment surface.

Vimacs requested:

1. A comparison report between EU and US NPR 2026 for market risk, with mandatory anchor references back to original rules.
2. A validation loop that guarantees every generated claim is traceable to original parsed text.

## Decision

Build a single sprint covering both deliverables, layered as:

- **Layer A — deterministic alignment** (extension of existing `align` stage): a new BM25 pairing `EU ↔ US_NPR_2026` written to `data/alignments/EU_vs_US_NPR_2026.jsonl` (and reverse). Uses the same schema/method as existing pairings (`align.lexical.v1`, top-k with `source_hashes`).
- **Layer B — comparison cards** (agent-driven via OpenCode skill, not in-pipeline LLM): a writer agent consumes Layer A + enriched side-cars and produces JSONL cards with mandatory anchor fields. Topic-cluster cards form the main report; section-by-section pairing forms an appendix.
- **Layer C — traceability validator** (`src/frtb_align/validate/`): pure-Python checks over the cards. Strict on v1: verbatim quote matching + token-overlap (Jaccard ≥ 0.7) for paraphrased claims. Embedding-cosine grounding was deferred (see Phase 3 decision below). Non-zero exit on failure; failed cards re-emitted to a `cards.failed.jsonl` for a bounded regeneration loop.

### Card schema (v1)

```jsonc
{
  "card_id": "mr.sbm.delta",                         // stable slug
  "topic": "Sensitivities-Based Method — Delta",
  "cluster": "SBM",                                  // taxonomy spine = BCBS MAR chapter headings
  "eu_anchors": [                                    // ≥1 if any EU claim is made
    {"node_id": "EU:Article.325h:p1", "heading_label": "Article 325h",
     "url": "https://eur-lex.europa.eu/...#art_325h.1",
     "source_hash": "sha256:..."}
  ],
  "us2026_anchors": [                                // ≥1 if any US claim is made
    {"node_id": "US_NPR_2026:§__.209:p17", "heading_label": "§__.209",
     "url": "https://www.federalregister.gov/...#p-3417",
     "source_hash": "sha256:..."}
  ],
  "summary_eu": "...",                               // every sentence must ground in eu_anchors
  "summary_us2026": "...",                           // every sentence must ground in us2026_anchors
  "differences": "...",                              // sentences must ground in at least one side
  "open_questions": ["..."],                         // free-form, validator-exempt
  "provenance": {
    "alignment_ids": ["sha256:..."],                 // hashes of Layer A rows that justified pairing
    "absence_evidence": {                             // for "X exists in EU but not US" claims
      "us2026_search_terms": ["..."],
      "max_alignment_score": 4.2,
      "threshold": 8.0
    }
  },
  "method": "compare.eu_us2026.v1",
  "hash": "sha256:..."
}
```

### Taxonomy spine

Clusters are taken from BCBS MAR section headings so the report structure stays stable regardless of how EU/US articles are renumbered:

`Scope & approaches`, `Trading book / banking book boundary`, `IMA approval & desk structure`, `P&L attribution test`, `Backtesting`, `NMRF`, `SBM — Delta`, `SBM — Vega`, `SBM — Curvature`, `DRC — non-securitisation`, `DRC — securitisation (non-CTP)`, `DRC — securitisation (CTP)`, `RRAO`, `Simplified standardised approach`, `Disclosures`.

### Validation rules (strict, v1)

1. **Anchor existence**: every `node_id` referenced in a card must exist in the corresponding parsed JSONL; the embedded `source_hash` must match the parsed node's `hash`. Mismatch → `stale_anchor` violation.
2. **Verbatim quote rule**: any text inside ASCII double quotes in summaries/differences must appear (whitespace-normalized, case-insensitive) in at least one declared anchor's `text`. Miss → `unverified_quote`.
3. **Sentence grounding**: split summaries/differences into sentences; for each sentence:
   - Compute **sentence-recall** = `|sentence_tokens ∩ anchor_tokens| / |sentence_tokens|` (content tokens, stopwords removed) against the concatenated text of its side's anchors.
   - Pass if `recall ≥ 0.7`. Otherwise → `unsupported_claim`.
   - v1 originally specified Jaccard token-overlap (decision logged Phase 3, 2026-05-25). During Phase 4 the metric was corrected to sentence-recall: symmetric Jaccard is unsuitable because anchor token-sets dominate sentence token-sets, driving Jaccard close to zero even when the anchor fully covers the claim. Threshold unchanged (0.7); semantics now match the intent ("the anchor must cover the sentence's claim vocabulary"). Embedding-cosine grounding remains deferred.
4. **Coverage symmetry**: any sentence in `differences` that uses absence language ("not present", "no equivalent", etc., from a closed list) must carry `provenance.absence_evidence` with `max_alignment_score < threshold`.

Validator exit codes: `0` clean, `1` violations present, `2` infrastructural error (missing model, schema parse failure).

### Regeneration loop

`make compare-eu-us2026` orchestrates:

1. Run Layer A alignment (idempotent; rebuilt if parsed hashes changed).
2. Invoke writer agent → `cards.jsonl`.
3. Run validator. If failures and iteration < N (default 3), re-emit failed cards with violation hints into `cards.failed.jsonl`, re-invoke writer scoped to that subset, merge results back, re-validate.
4. After N, fail loudly listing remaining violations. No silent partial success.

## Alternatives considered

- **In-pipeline LLM client**: rejected for v1 — keeps `frtb_align` deterministic and pure-Python, consistent with the existing split where semantic work lives in the OpenCode agent harness (per `AGENTS.md`).
- **Per-section pairing only**: rejected as primary view — too noisy for a reader and hides topic-level structural differences. Kept as appendix.
- **Advisory validation**: rejected — for a legal-text comparison, unsupported claims are the failure mode we are explicitly trying to prevent.

## Trade-offs / risks

- v1 Jaccard-only grounding will likely reject legitimate paraphrases whose vocabulary diverges from the source (e.g. US "covered position" vs EU "trading book position"). The writer SKILL mitigates this by encouraging exact regulatory wording for claim verbs; calibration in Phase 5 will surface the false-negative rate. Adding `sentence-transformers` later remains an option but is no longer a Phase 3 blocker.
- Cluster taxonomy anchored to BCBS MAR may need a "miscellaneous" bucket for EU-only or US-only content (e.g., EU Article 325az permission process, US `§__.201` reservations of authority).
- Jaccard threshold (0.7) is a guess; will be calibrated during Phase 5 retrospective with a small gold set. Embedding-cosine path (if reintroduced) will be calibrated jointly.
