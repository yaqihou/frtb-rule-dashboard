"""Tests for the cross-doc dictionary merge stage (Phase 5)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from frtb_align.dictionary.merge import build_cross_doc


def _tid(canonical: str, category: str) -> str:
    return hashlib.sha256(f"{canonical.lower()}|{category}".encode()).hexdigest()[:16]


def _hash(term: dict) -> str:
    payload = json.dumps(
        {k: term[k] for k in ("canonical_term", "category", "definition", "aliases")},
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def _term(canonical: str, category: str, definition: str, aliases=None,
          confidence=0.9, review_status="auto") -> dict:
    aliases = aliases or []
    t = {
        "term_id": _tid(canonical, category),
        "canonical_term": canonical,
        "aliases": sorted(set(aliases)),
        "definition": definition,
        "category": category,
        "docs": [],
        "source_candidate_ids": [f"cand-{canonical.lower().replace(' ', '-')}"],
        "source_quotes": [{"doc": "X", "node_id": "n", "quote": canonical}],
        "confidence": confidence,
        "review_status": review_status,
        "stage_version": "dictionary.llm.v1",
        "hash": "",
    }
    t["hash"] = _hash(t)
    return t


def _write(doc_dir: Path, terms: list[dict]) -> None:
    doc_dir.mkdir(parents=True, exist_ok=True)
    (doc_dir / "terms.jsonl").write_text(
        "".join(json.dumps(t) + "\n" for t in terms), encoding="utf-8"
    )


def test_merge_collapses_same_term_across_docs(tmp_path):
    root = tmp_path / "dictionary"
    _write(root / "BCBS", [
        _term("Vega Risk", "risk_factor", "BCBS definition of vega risk.", ["VR"]),
    ])
    _write(root / "EU", [
        _term("vega risk", "risk_factor", "EU definition of vega risk.",
              ["vega risk factors"]),
    ])
    build_cross_doc(root)
    out = (root / "cross_doc" / "terms.jsonl").read_text().splitlines()
    merged = [json.loads(line) for line in out]
    assert len(merged) == 1
    term = merged[0]
    assert term["term_id"] == _tid("Vega Risk", "risk_factor")
    assert term["docs"] == ["BCBS", "EU"]
    # canonical wins by frequency tie → lexicographic; both single-vote so first lex
    assert term["canonical_term"] in {"Vega Risk", "vega risk"}
    # the loser becomes an alias
    assert {"VR", "vega risk factors"}.issubset(set(term["aliases"]))
    assert set(term["per_doc_definitions"].keys()) == {"BCBS", "EU"}
    # review_status downgrades to needs_review because canonical_terms differ
    assert term["review_status"] == "needs_review"


def test_merge_preserves_unique_terms(tmp_path):
    root = tmp_path / "dictionary"
    _write(root / "BCBS", [_term("Curvature Risk", "risk_factor", "definition A")])
    _write(root / "US", [_term("Liquidity Horizon", "metric", "definition B")])
    build_cross_doc(root)
    out = (root / "cross_doc" / "terms.jsonl").read_text().splitlines()
    merged = [json.loads(line) for line in out]
    assert len(merged) == 2
    docs_per_term = {t["canonical_term"]: t["docs"] for t in merged}
    assert docs_per_term["Curvature Risk"] == ["BCBS"]
    assert docs_per_term["Liquidity Horizon"] == ["US"]


def test_merge_index_summary(tmp_path):
    root = tmp_path / "dictionary"
    _write(root / "A", [
        _term("Market Risk", "risk_class", "def"),
        _term("CVA", "metric", "def"),
    ])
    _write(root / "B", [
        _term("market risk", "risk_class", "def"),
    ])
    build_cross_doc(root)
    index = json.loads((root / "cross_doc" / "terms_index.json").read_text())
    assert index["terms_total"] == 2
    assert index["by_category"] == {"metric": 1, "risk_class": 1}
    assert index["by_doc_count"] == {"1": 1, "2": 1}
    assert index["per_doc_coverage"] == {
        "A": {"terms_in_doc": 2, "shared_with_other_docs": 1},
        "B": {"terms_in_doc": 1, "shared_with_other_docs": 1},
    }


def test_merge_primary_definition_picks_highest_confidence(tmp_path):
    root = tmp_path / "dictionary"
    _write(root / "A", [
        _term("Foo", "metric", "low-conf def", confidence=0.6, review_status="needs_review"),
    ])
    _write(root / "B", [
        _term("Foo", "metric", "high-conf def", confidence=0.95, review_status="auto"),
    ])
    build_cross_doc(root)
    out = (root / "cross_doc" / "terms.jsonl").read_text().splitlines()
    [merged] = [json.loads(line) for line in out]
    assert merged["primary_definition_doc"] == "B"
    assert merged["definition"] == "high-conf def"
    # any non-auto member → needs_review
    assert merged["review_status"] == "needs_review"
    assert merged["confidence"] == 0.95
