
## 1. Background

This project is to design and implement an actual pipeline for a specific document processing ingestion -- FRTB rules indexing and alignment. 

The original FRTB rule was proposed by BCBS and different countries have their own adaptions and hence we have rule like US NPR 2023 (a.k.a. US Basel 3 Endgame), US NPR 2026 (a.k.a. US Basel 3 Expanded), and EU rule. We would like to design and implement the pipeleine for two goal:

1. Indexing and Structuring: the raw texts of each rule document are in HTML or PDF and not friendly for LLM to process and query. We would need to convert them into a more structured format -- proposed to be a JSON index with parsed content, which is more LLM-friendly and can be easily queried (via `jq` for example). The indexing process should be able to handle the complexity of the documents, including sections, subsections, tables, and references.
2. Text Alignment: the different versions of the rules (US NPR 2023, US NPR 2026, and EU rule) have a lot of overlaps (since they are simply the adaptions of the same framework) but also some differences in actual texts. For example, they may use slightly different language, terminology, or structure (name, order, etc). The actual content could also be different. We would like to align the texts across these versions to identify the commonalities and differences. This alignment can help us understand how the rules evolve over time and across jurisdictions, and can also facilitate comparative analysis. Related Keyword: Semantic Textual Similarity (STS)

In the meantime, we would also like to extract the common terminology and definitions to maintain a centralized data dictionary.


## 2. Expected Delivery

### 2.1. Implementation

**What we are building is a consolidated, reusable PIPELINE — not one-off chat outputs.** Ad-hoc prompting against a single document inside a chat session is explicitly *not* the deliverable. The pipeline must be repeatable, version-controlled, and applicable across different rule documents and future versions of the same documents (e.g. a future final rule replacing US NPR 2026) with no manual rework beyond an adapter tweak.

Concretely, the deliverable comprises four layers:

1. **Deterministic Python code** — source parsers (one adapter per source family), schema/validation, hashing, lexical retrieval (BM25), reporting (Jinja2). Lives under `src/frtb_align/`, runnable via `make parse | enrich | align | dictionary | report`.
2. **Versioned agent / agent-skill / prompt definitions** — each LLM-driven step (enrichment, query expansion, precision-pass classification, dictionary normalization) is encoded as a versioned prompt template (`prompts/<step>.vN.md`) and an agent-skill spec where applicable, so a fresh run of the pipeline produces deterministic-by-version artifacts and re-runs can target a single step.
3. **Auxiliary infrastructure modules** — structured logging (`structlog`), idempotent/resumable orchestration keyed by content hash, disk-based LLM response cache keyed by `(prompt_hash, input_hash, model)`, configuration (`config/pipeline.yaml`, `config/structural_map.yaml`), and a test harness with per-adapter golden fixtures.
4. **Deployment & monitoring surface** — a `Makefile` (or `just`) front-end and a single pipeline-run report (`reports/run_<timestamp>.html`) showing per-stage timings, token counts, costs, cache hit-rate, failures, and coverage telemetry. Stages emit artifacts to `data/<stage>/...` so any stage can be re-run in isolation.

The HTML reports/dashboards under §3.8 are products *of* the pipeline (for human review of indexing and alignment results), not the pipeline itself.

### 2.2. Pipeline Design Document (Whitepaper)

Besides the actual implementation, we could also like to generalize the discussion (using this actual use case as the starting point) to a more general pipeline design for document processing and analysis. This design document (or whitepaper) should outline the key components of the pipeline, the challenges and considerations in designing such a pipeline, and best practices for implementation.

## 3. Proposed Implementation Specifications

### 3.1. Source Inventory & Data-Driven Findings (2026-05-22 audit)

A direct inspection of `reference/` was performed before locking the design. Key facts:

| Doc | Format | Size | Structural counts | In-scope locator |
|---|---|---|---|---|
| **BCBS MAR** | HTML (`bis.org`) | 4.4 MB | 15 chapters (MAR10–MAR99); **654 numbered leaf paragraphs**; 45 tables; 122 inline `bcbsformula` (MathML-style); 95 footnotes; FAQ togglers | entire file |
| **US NPR 2023** | Federal Register XML | 2.5 MB | 9 PARTs; substantive text only in OCC Part 3; 347 `<AMDPAR>` amendatory instructions; 140 `<SECTNO>` | **Subpart F** (Market Risk + CVA), 23 sections (`§ __.201–.224`) |
| **US NPR 2026** | **Both** Federal Register XML (3.0 MB; 425 `<AMDPAR>`, 97 `<SECTNO>`, 210 `<GPH>` placeholders) **and** rendered HTML (7.0 MB; 210 `document-graphic` blocks with PNG formula assets in `US-NPR-2026/US-NPR-2026_files/`, 14 HTML `<table>`, 788 footnote anchors, `amendment-part` blocks) | **Subpart F** under "Text of Common Rule" |
| **EU CRR** | EUR-Lex HTML | 13 MB | **Consolidated text valid 01.01.2026** (post-CRR3, cites Reg 2024/1623); 732 unique Articles; 9 163 `norm` paragraphs; 4 385 `tbl-norm` rows; FRTB block = `Article 325` + `325a…325az` + `325ba…325bp` (~43 articles) | **Articles 325–377** only |

**Format-choice policy for US NPR 2026** (now that both formats are on disk):

- **Primary parse target: the XML.** It is the authoritative source for the amendatory grammar (`<AMDPAR>` → `<EXTRACT>`), section numbering (`<SECTNO>`), and clean preamble/rule separation. The HTML rendering is post-processed and merges some structural cues.
- **Secondary asset source: the HTML bundle.** The HTML provides (a) the **rendered PNG of every formula** as a local file (e.g. `EP27MR26.080_original_size.png`) keyed by `<GPH>/<GID>` in the XML, and (b) human-rendered table HTML for visual report embedding. The `fedreg` adapter joins XML node ↔ HTML asset by GID and stores `formulas[].image_path` pointing at the local PNG.
- **No OCR.** Formula PNGs are referenced for human review/reporting only; alignment still uses surrounding prose (per the original §3.0 issue list).
- The same dual-source pattern should be applied to **US NPR 2023** when/if the rendered HTML is added — the adapter is parametric over `(xml_path, html_assets_dir?)`.

Confirmed by the data:

1. **BCBS as canonical anchor is viable.** 654 leaf paragraphs is a tractable spine; DOM is exceptionally clean (`div.basel_paragraph` → `a.paragraph_anchor.bcbs_anchor` with id + `div.title` + `div.content`).
2. **All four sources are on the same 2026 vintage** — EU is post-CRR3 (consolidated 01.01.2026); BCBS anchors carry a `20230101` snapshot tag; US NPRs are the 2023 and 2026 proposals as published. No version-skew problem.
3. **No PDFs present.** `pymupdf` / `pdfplumber` are dropped from Stage 1 deps; re-introduce only if a future RTS or similar is added.
4. **EU is English-only** in this corpus → Open Q (EU language) resolved: align EN only.
5. **Sprint order BCBS → US → EU is correct**: BCBS HTML is the cleanest source by a wide margin; Fed-Reg XML is the messiest; EU is the largest.

Issues surfaced by the data (informing §3.1–§3.8 below):

- **Federal Register amendatory format**: US XMLs are ~70 % preamble (Roman-numeral discussion `I–XI`) and `<AMDPAR>` instructions wrapping the actual rule inside `<EXTRACT>` blocks. Generic HTML/XML parsing will not work — a dedicated `fedreg` adapter is required, and the preamble must be parsed as a **separate `commentary` doc-type** (it is gold for explaining US-vs-BCBS deltas).
- **US formulas are images** (`<GPH>` + `<GID>`, 197 / 210 in the XML). For NPR 2026 the rendered HTML bundle ships the corresponding PNGs locally, so the adapter can resolve `GID` → `image_path` and embed the rendered formula in reports for human review. **No OCR** — alignment still relies on prose around the formula; formula-equivalence is a known weak point and documented as such.
- **BCBS anchor IDs are non-canonical** (`paragraph_MAR_10_20230101_10_1`). Parser must normalize to `MAR10.1` and preserve the original as `source.anchor` for round-trip.
- **EU CRR table density is misleading**: most of 4 385 `tbl-norm` are layout grids, not data tables. A heuristic classifier is needed (≥2 columns of short/numeric tokens → data; else layout).
- **Structural deletion is real, not theoretical**: US NPR 2026 declares "Single Set of Risk-Based Requirements" and "Removal of Internal Models" → BCBS MAR30–MAR33 (IMA) likely has **no US 2026 counterpart at all**. Alignment must support chapter-level "deleted / replaced".
- **Definition blocks are monolithic** in US `§ __.202 Definitions` and EU `Article 325b Definitions` — one long alphabetical paragraph containing many terms. Node-level `obligation_type == "definition"` is insufficient.

### 3.2. Resolved scope decisions (Vimacs, 2026-05-22)

1. **Split BCBS MAR into two top-level parts** for the whole pipeline:
   - **MAR-Market-Risk (in scope)** — MAR10, MAR11, MAR12, MAR20–MAR23 (SBA core), MAR30–MAR33 (IMA), MAR99 (IMA guidance).
   - **MAR-CVA (deferred)** — MAR50 family.
   - **Also deferred for now**: MAR40 (Simplified Standardised Approach) and MAR90 (Transitional).
   - The same split applies to the equivalent portions of US Subpart F and EU CRR Title IV.
2. **Embeddings are out of scope.** Alignment will rely on **lexical methods only** — see §3.4.
3. **US NPR preamble** (`I–XI` Roman-numeral discussion) is parsed as a separate `commentary` doc-type, linked to the rule sections it discusses; not directly aligned against BCBS but used as context for explaining deltas.

### 3.3. Inputs & Source Corpus

- Input formats observed: **HTML (BCBS, EU)** and **Federal Register XML (US)**. No PDFs in the current corpus.
- Four primary source documents in scope, all under `reference/`:
  - **BCBS FRTB** consolidated framework (MAR10–MAR99), HTML from `bis.org`. ID - `BCBS`.
  - **US NPR 2023** (Basel III Endgame / B3EG), Federal Register XML. ID - `US_NPR_2023`.
  - **US NPR 2026** (Basel III Expanded), Federal Register XML. ID - `US_NPR_2026`.
  - **EU CRR** consolidated text 2026-01-01 (post-CRR3, Reg 2024/1623), EUR-Lex HTML. ID - `EU`.
- **Canonical anchor**: BCBS MAR. Every jurisdictional clause aligns *to* a MAR paragraph or is flagged jurisdiction-specific. Avoids N×N.
- **Scope partitioning** (per §3.0.1): each doc is split into two virtual sub-corpora — `<doc>/market-risk` (in scope) and `<doc>/cva` (deferred). A third bucket `<doc>/other` captures non-MAR-equivalent material (e.g. US Subparts D/E credit-risk text, EU non-FRTB articles) which is **skeleton-parsed only** (headings + 1-line summary), not deep-parsed.
- Source files are already in `reference/`; **no fetcher in Sprint 01**. A snapshot manifest (`reference/MANIFEST.json` with sha256 + retrieved-at) is added so reruns are reproducible.

### 3.4. Stage 1 — Parsing & Structuring

> **Resolved (deep-link URLs for chat/agent queries).** Yes — every emitted node carries `source.url` as a directly-clickable deep link back to the authoritative public source, so any downstream agent/skill answer can cite a one-click jump-to-paragraph URL. URL construction per adapter:
> - **BCBS**: `https://www.bis.org/basel_framework/chapter/MAR/{chapter}.htm?inforce=20230101&published=20200327#{raw_anchor}` (e.g. `…/MAR/21.htm?…#paragraph_MAR_21_20230101_21_4`). Both `published` and `inforce` query params are required by `bis.org` to land on the snapshot the corpus was captured from; both are read from `config/pipeline.yaml` so a future re-snapshot only changes config.
> - **US Federal Register (NPR 2023, NPR 2026)**: `https://www.federalregister.gov/documents/{year}/{mm}/{dd}/{fr_doc_no}/{slug}#p-{paragraph_seq}` for prose, plus a fallback `…#{sectno_slug}` (e.g. `#__-211`) for section-level anchors. The `fr_doc_no` and `slug` are read from the XML `<FRDOC>` / `<HD>` once per document and cached in `index.json`; the per-paragraph `p-N` counter is the global `<P>` ordinal Federal Register uses in the rendered HTML.
> - **EU CRR**: `https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:02013R0575-20260101#{article_anchor}` where `article_anchor` is the EUR-Lex `id` on `<div class="eli-subdivision" id="…">` (e.g. `art_325f`, `art_325f.2` for paragraph 2). CELEX id `02013R0575-20260101` is the consolidated-text id Vimacs already used to retrieve the file and is pinned in `MANIFEST.json`.
>
> Anchors that cannot be deep-linked at sub-paragraph granularity (e.g. an unnumbered sub-item) fall back to the nearest parent anchor and set `source.url_granularity ∈ {"paragraph","section","chapter"}` so the agent can be transparent about precision.

- Deterministic Python pipeline (no LLM in this stage) producing a structured JSON index.
- **Per-source adapters** (one parser per format family, sharing a common emit-schema):
  - `parse/adapters/bcbs.py` — HTML via `selectolax` (fast) with `lxml` fallback. Walk `div.basel_paragraph`; carry chapter-header → section-header → numbered leaf hierarchy; capture `bcbsformula` (MathML) verbatim, `bcbstable` as structured rows + markdown rendering, `basel_framework_fn` as footnotes attached to the owning leaf, FAQ togglers as a sibling artifact (`kind: "faq"`).
  - `parse/adapters/fedreg.py` — Federal Register XML (`PRORULE`/`SUBPART`/`SECTION`/`SECTNO`/`SUBJECT`/`P`/`FP`/`EXTRACT`/`AMDPAR`/`GPH`/`FTNT`). Must:
    1. Separate `<PREAMB>` + Roman-numeral `<HD SOURCE="HD1">` blocks → emit as a **separate `commentary` doc** (`<doc_id>_commentary`).
    2. Apply `<AMDPAR>` instructions to assemble effective rule text out of `<EXTRACT>` blocks → emit as the **`rule` doc** (`<doc_id>`).
    3. Treat `<GPH>` as an opaque formula placeholder; record `GID` and surrounding prose for alignment context. When a rendered HTML bundle is provided alongside the XML (as for NPR 2026), resolve `GID` → local PNG `image_path` and attach it to the node's `formulas[]` for report rendering. No OCR.
  - `parse/adapters/eurlex.py` — EUR-Lex HTML. **Pre-filter to Articles 325–377** before deep parse (keeps cost bounded; ~5–10 % of the file). Walk `eli-subdivision` / `title-article-norm` / `norm`. Heuristic-classify `tbl-norm` into `data` vs `layout` (≥2 columns of short/numeric tokens → `data`); only `data` tables are emitted structurally.
- **Dependencies**: `selectolax`, `lxml`, `beautifulsoup4` (fallback). **Dropped from Sprint 01**: `pymupdf`, `pdfplumber` (no PDFs in corpus).
- **Anchor normalization**: BCBS raw anchor `paragraph_MAR_10_20230101_10_1` → canonical `MAR10.1`. US `<SECTNO>` `§ __.211` → `US_NPR_2023:§__.211`. EU `Article 325bb` → `EU:Art.325bb`. Always preserve the raw form in `source.anchor` for round-trip.
- **Canonical node schema** (one JSON object per leaf clause):
  ```json
  {
    "doc_id": "BCBS",
    "scope": "market-risk",            // market-risk | cva | other | commentary
    "node_id": "MAR21.4",
    "path": ["MAR", "MAR21", "Process to calculate the capital requirement", "MAR21.4"],
    "node_kind": "paragraph",          // chapter | section | paragraph | sub-paragraph | table | formula | footnote | faq
    "heading": "Sensitivities-based method",
    "text": "...",
    "tables": [{"rows": [...], "markdown": "...", "kind": "data"}],
    "formulas": [{"format": "mathml|image", "content": "...", "gid": "..."}],
    "footnotes": [...],
    "cross_refs": ["MAR21.5", "MAR22.1"],
    "source": {"file": "reference/...", "anchor": "paragraph_MAR_10_20230101_10_1",
               "url": "...", "retrieved_at": "...", "char_span": [start, end]},
    "hash": "sha256:..."
  }
  ```
- **Output layout**: `data/parsed/<doc_id>/{market-risk,cva,other,commentary}.jsonl` plus a flat `index.json` per doc (chapter→section→leaf tree, doc-level counts, hash manifest).
- Hash on raw text lets us detect upstream changes and invalidate downstream summaries/alignments incrementally.

### 3.5. Stage 2 — Semantic Summarization & Ontology Enrichment (LLM)

- Divide-and-conquer over the structural units produced by §3.2 — **no token-based chunking**; the legal hierarchy already gives natural units.
- **Two granularities** are processed:
  1. **Leaf-level** (paragraph): rich per-node enrichment, used for alignment and dictionary stages.
  2. **Section-/subpart-level** (e.g. BCBS chapter section, US `<SUBPART>`, EU article): a longer narrative summary, since each section is largely self-contained and is the natural unit a human reviewer reads.
- **Per-node enrichment artifact** (ontology — keep narrow + machine-checkable):
  ```json
  {
    "node_id": "MAR21.4",
    "doc_id": "BCBS",
    "scope": "market-risk",
    "summary": "1–3 sentence plain-English gist",
    "topics": ["DRC", "GIRR", "vega risk"],          // controlled vocab, see §3.5
    "defined_terms": ["sensitivity", "risk bucket"],  // forward link to §3.5
    "lexical_keywords": ["delta", "bucket k", "WS_k"],// for §3.4 lexical retrieval
    "expanded_queries": ["...", "..."],               // query-expansion outputs (§3.4)
    "references_out": ["MAR21.5"],
    "obligation_type": "definition | calculation | requirement | exemption | scope",
    "prompt_version": "summarize_clause.v1",
    "model": "...",
    "input_hash": "sha256:..."
  }
  ```
- Prompt templates are versioned (`prompts/summarize_clause.vN.md`) and the version stored in every artifact so we can re-run selectively.
- **Model pinning**: one model per sprint, recorded in `config/pipeline.yaml`. Default proposal: Claude Sonnet via OpenCode; model-agnostic interface but no live swapping mid-sprint.

### 3.6. Stage 3 — Alignment (Lexical-only, Embedding-free)

**Decision (Vimacs, 2026-05-22): embeddings are out of scope.** Alignment is a layered lexical + LLM pipeline.

- **Layered recall** — instead of an embedding nearest-neighbour search, we narrow candidates with three cheap, deterministic priors run *in series*:
  1. **Structural prior** (hand-curated, versioned in `config/structural_map.yaml`): coarse BCBS-chapter ↔ EU-article-range ↔ US-section-range bands, e.g. `MAR21 SBM ↔ EU Art.325e–325ar ↔ US §__.209–.212`. Authored once, ~30–50 rows, reviewed by a human.
  2. **Lexical retrieval (BM25)** over leaf `text + heading + lexical_keywords` within the structural band. Legal text has very high terminology signal (`delta`, `vega`, `GIRR`, `DRC`, `JTD`, `RRAO`, `PLA`, `ES`, `bucket k`, …) so BM25 alone typically returns the right anchor in top-5.
  3. **Agentic Query Expansion** (LLM-driven, no embeddings): for each BCBS anchor, an LLM agent produces a small set of paraphrases / synonym sets / formal-symbol variants → each is issued as a BM25 query → results are union-ranked (reciprocal-rank fusion). Expansions are cached keyed by `(anchor_hash, prompt_version, model)`. This is the **primary research thread** to invest in.
- **Precision pass (LLM)** — for each candidate pair, classify the relation, with rationale + confidence. Expanded relation enum (data confirms this is needed — e.g. US 2026 deletes IMA entirely):
  - `equivalent | paraphrase | broader | narrower | partial-overlap | jurisdiction-addition | jurisdiction-omission | structural-merge | structural-split | replaced | deleted | unrelated`.
- **Multi-granularity alignment** — alignment runs at **chapter / section / paragraph** levels. A chapter-level `deleted` (e.g. BCBS MAR30–33 vs US 2026) short-circuits paragraph-level work under it.
- **Alignment artifact**:
  ```json
  {
    "anchor": "MAR21.4",
    "anchor_level": "paragraph",                       // chapter | section | paragraph
    "matches": [
      {
        "doc_id": "US_NPR_2023", "node_id": "§__.211(c)",
        "relation": "equivalent", "confidence": 0.92,
        "match_cardinality": "1-1",                    // 1-1 | 1-N | N-1 | N-N
        "evidence": {"bm25_score": 18.4, "expansion_hits": 3},
        "rationale": "...", "delta": null
      },
      {
        "doc_id": "EU", "node_id": "Art.325f(2)",
        "relation": "partial-overlap", "confidence": 0.78,
        "match_cardinality": "1-N",
        "delta": "EU adds carve-out for ..."
      }
    ],
    "no_match_reason": null                            // populated when all candidates rejected
  }
  ```
- **Coverage telemetry**: every BCBS anchor without any match per jurisdiction is logged with the closest rejected candidates, for human review.

### 3.7. Stage 4 — Data Dictionary Extraction

- Centralized data dictionary of defined terms across all rules. `obligation_type=="definition"` alone is **insufficient** — confirmed by data: US `§ __.202` and EU `Article 325b` are monolithic alphabetical definition blocks; BCBS MAR21 embeds many inline definitions.
- **Multi-channel extractor** (combine, don't pick one):
  1. **Structural channel** — known definition sections (BCBS MAR10, US `§ __.202`, EU `Art. 325b`) are split entry-by-entry on bold/italic term lead-ins.
  2. **Regex channel** — patterns: `"X means …"`, `"X refers to …"`, `"For the purposes of this …, X is …"`, `"… (X)"` after first introduction of an acronym.
  3. **Lexical/frequency channel** — candidate mining over the whole corpus: rare capitalised n-grams, defined acronyms, terms appearing in `Defined Terms` lists in summary artifacts.
  4. **Cross-reference channel** — terms that other nodes' `defined_terms` field points to but which are not yet captured.
- **LLM normalization** — given a candidate term + its source passages across jurisdictions, the LLM emits canonical `{term, jurisdiction, definition, source_node_id, aliases, acronym}`.
- **Clustering** — case/plural/acronym-normalized term keys produce per-term comparison cards (one row per jurisdiction).
- **Output**: `data/dictionary/terms.jsonl` + generated `dictionary.html` browser.

### 3.8. Stage 5 — Reporting & Visualization

- Static HTML generated from Jinja2 templates (no server needed, easy to share). Single-page React/Svelte only if interactivity demands it later.
- Reports / dashboards:
  - **Coverage report** — % of BCBS nodes matched in each jurisdiction; per-chapter heatmap (highlights MAR30–33 / IMA gap for US 2026).
  - **Alignment browser** — anchor node → side-by-side jurisdictional texts with relation label and diff highlighting; jump-to-commentary panel for US.
  - **Dictionary browser** — term → definitions across jurisdictions, with provenance links.
  - **Pipeline run report** — per-stage timings, token counts, costs, failures, cache hit-rate.
  - **Commentary linkage view** — US Roman-numeral discussion ↔ rule section it discusses ↔ BCBS anchor.

### 3.9. Cross-cutting Concerns

- **Configuration**: `pyproject.toml` + `config/pipeline.yaml` (paths, model IDs, prompt versions) + `config/structural_map.yaml` (the curated BCBS↔EU↔US band map from §3.4).
- **Logging**: structured JSON logs (`structlog`); every LLM call logged with prompt hash, model, tokens, cost.
- **Error handling**: every stage is **idempotent and resumable** — keyed by content hash so re-runs skip unchanged inputs.
- **Caching**: disk cache for LLM responses keyed by `(prompt_hash, input_hash, model)`; separate cache for BM25 indexes (rebuilt only on hash change).
- **Testing**: golden-file tests for each parser adapter; snapshot tests for prompts; small fixture corpus (a handful of leaves from each doc) checked into repo.
- Env/deps via `uv` per global policy. `Makefile` (or `just`) exposing `make parse | enrich | align | dictionary | report`.

### 3.10. Proposed Repo Layout

```
src/frtb_align/
  parse/
    adapters/
      bcbs.py            # BCBS MAR HTML
      fedreg.py          # US Federal Register XML (rule + commentary split)
      eurlex.py          # EU CRR HTML (Articles 325–377 deep-parse)
    common.py            # shared schema, anchor normalization, table classifier
  enrich/                # LLM clause summaries + ontology fields (§3.3)
  align/
    structural.py        # structural-map gating
    lexical.py           # BM25 index + scoring
    expansion.py         # agentic query expansion (no embeddings)
    classify.py          # LLM precision-pass classifier
  dictionary/            # multi-channel term extraction (§3.5)
  report/                # Jinja2 HTML generators
  common/                # schemas, caching, logging, hashing
prompts/                 # versioned prompt templates
config/
  pipeline.yaml
  structural_map.yaml    # curated BCBS↔EU↔US bands
reference/               # raw source HTML/XML (+ MANIFEST.json with sha256)
data/
  parsed/<doc_id>/{market-risk,cva,other,commentary}.jsonl
  enriched/<doc_id>/*.jsonl
  alignments/*.jsonl
  dictionary/terms.jsonl
reports/                 # generated HTML
tests/
  fixtures/              # small leaf samples per adapter
```

### 3.11. Suggested Sprint Decomposition (preview for IP stage)

1. **Sprint 01 — Skeleton & BCBS parser** (`market-risk` scope only): repo scaffolding, `parse/adapters/bcbs.py`, anchor normalization, golden tests on MAR10 / MAR21 (with tables + formulas) / MAR22; emit `index.json`; draft `config/structural_map.yaml` (manually curated BCBS-chapter → EU-article-band → US-section-band) seeded from the §3.0 audit.
2. **Sprint 02 — Fed-Reg adapter (US NPR 2023)**: `parse/adapters/fedreg.py` with preamble/commentary split, `<AMDPAR>` resolution, `<GPH>` placeholder handling; Subpart F deep-parse + Subpart E/other skeleton-parse; commentary doc emitted separately.
3. **Sprint 03 — EU adapter + US NPR 2026**: `parse/adapters/eurlex.py` on Articles 325–377 with table classifier; reuse fedreg adapter for US 2026 (same XML grammar, different content).
4. **Sprint 04 — Enrichment stage (§3.3)** with prompt iteration on a small BCBS slice (~30 leaves spanning MAR10/21/22/31).
5. **Sprint 05 — Alignment v1 (lexical, BCBS ↔ US 2023)**: structural prior + BM25 + first cut of query expansion; LLM precision pass; coverage report.
6. **Sprint 06 — Alignment v2**: add EU and US 2026; multi-granularity (chapter/section/paragraph); structural-deletion handling for MAR30–33 vs US 2026.
7. **Sprint 07 — Dictionary extraction** (multi-channel, §3.5).
8. **Sprint 08 — Reporting / dashboards** (§3.6), including commentary linkage view.
9. **Sprint 09 — CVA add-on** (lift the deferral from §3.0.1): re-run pipeline on `cva` scope, extend structural map for MAR50 ↔ EU Title VI ↔ US Subpart F CVA.
10. **Sprint 10 — Whitepaper generalization.**

## 4. Open Questions for Vimacs

Resolved 2026-05-22:

- ~~Source acquisition~~ → local copies in `reference/`; add `MANIFEST.json` with sha256, no fetcher in Sprint 01.
- ~~Anchor choice~~ → BCBS MAR is canonical anchor; per-doc scope split into `market-risk` / `cva` / `other` / `commentary`.
- ~~EU language~~ → EN only (corpus is the EUR-Lex EN consolidated text).
- ~~Embeddings~~ → out of scope; lexical-only with agentic query expansion (§3.4).
- ~~Scope of FRTB~~ → market-risk in scope (MAR10/11/12/20–23 SBA + MAR30–33 IMA + MAR99 IMA guidance); CVA / SSA (MAR40) / Transitional (MAR90) deferred.
- ~~US preamble handling~~ → parsed as a separate `commentary` doc-type linked to the rule sections it discusses.

Still open:

1. **LLM provider/model** — confirm Claude Sonnet via OpenCode as the pinned model for Sprints 01–05, or prefer something else?
2. **Whitepaper audience** — internal engineering reference or external publication? Affects depth/tone.
3. **Structural map authorship** — Claude drafts `config/structural_map.yaml` from a first read of all four docs, Vimacs reviews? Or Vimacs authors and Claude validates?
4. **Commentary alignment depth** — link US commentary only to US rule sections (1-hop), or also propagate to the BCBS anchor those rule sections align to (2-hop)?
5. **Re-introduction of CVA / MAR40 / MAR90** — target sprint (currently slotted as Sprint 09) or push to whitepaper phase?