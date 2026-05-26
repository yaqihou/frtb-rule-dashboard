"""Tests for Stage B schemas and the dictionary-terms validator."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from frtb_align.common.schema import (
    Candidate,
    CandidateEvidence,
    CandidateType,
    DictionaryTerm,
    RejectedCandidate,
    ReviewStatus,
    SourceQuote,
    TermCategory,
    TermsIndex,
    TermsRun,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = REPO_ROOT / "scripts" / "validate_dictionary_terms.py"


def _make_candidate(
    *,
    cid: str = "c1",
    surface: str = "Expected Shortfall",
    doc: str = "BCBS",
    node_id: str = "MAR33.1",
    quote: str = "The Expected Shortfall must be calculated daily.",
) -> Candidate:
    return Candidate(
        candidate_id=cid,
        surface=surface,
        candidate_type=CandidateType.DEFINED_TERM,
        docs=[doc],
        occurrence_count=1,
        evidence=[
            CandidateEvidence(
                doc=doc,
                node_id=node_id,
                context_before="",
                context_match=quote,
                context_after="",
            )
        ],
        hash="sha256:" + "0" * 64,
    )


def _make_term(
    *,
    term_id: str = "t1",
    canonical: str = "Expected Shortfall",
    candidate_ids: list[str] | None = None,
    quotes: list[SourceQuote] | None = None,
) -> DictionaryTerm:
    return DictionaryTerm(
        term_id=term_id,
        canonical_term=canonical,
        aliases=["ES"],
        definition="Risk measure giving the average loss beyond the VaR threshold.",
        category=TermCategory.METRIC,
        docs=["BCBS"],
        source_candidate_ids=candidate_ids or ["c1"],
        source_quotes=quotes
        if quotes is not None
        else [
            SourceQuote(
                doc="BCBS",
                node_id="MAR33.1",
                quote="The Expected Shortfall must be calculated daily.",
            )
        ],
        confidence=0.95,
        review_status=ReviewStatus.AUTO,
        hash="sha256:" + "1" * 64,
    )


def test_dictionary_term_requires_source_quote_or_rejects_at_validator() -> None:
    # Pydantic does not enforce non-empty source_quotes (legal at schema level),
    # so the validator script is the enforcer. Confirm the model accepts an empty
    # list (so the validator's check is the source of truth).
    term = DictionaryTerm(
        term_id="t",
        canonical_term="X",
        aliases=[],
        definition="d",
        category=TermCategory.METRIC,
        docs=["BCBS"],
        source_candidate_ids=["c1"],
        source_quotes=[],
        confidence=0.5,
        hash="h",
    )
    assert term.source_quotes == []


def test_confidence_bounds() -> None:
    with pytest.raises(ValidationError):
        DictionaryTerm(
            term_id="t",
            canonical_term="X",
            aliases=[],
            definition="d",
            category=TermCategory.METRIC,
            docs=["BCBS"],
            source_candidate_ids=["c1"],
            source_quotes=[],
            confidence=1.5,
            hash="h",
        )


def test_terms_index_round_trip() -> None:
    idx = TermsIndex(
        doc_id="BCBS",
        terms_total=2,
        by_category={"metric": 1, "methodology": 1},
        by_review_status={"auto": 2, "needs_review": 0},
        source_hashes={"candidates.jsonl": "sha256:abc"},
        generated_at="2026-05-24T12:00:00Z",
        runs=[
            TermsRun(
                run_id="r1",
                started_at="2026-05-24T11:00:00Z",
                finished_at="2026-05-24T12:00:00Z",
                candidates_processed=10,
                terms_added=2,
                terms_merged=0,
                rejected=8,
                agent="frtb-pipeline-orchestrator",
                model="claude-opus-4.7",
            )
        ],
    )
    serialized = idx.model_dump_json()
    assert TermsIndex.model_validate_json(serialized) == idx


def _write_doc(
    doc_dir: Path,
    candidates: list[Candidate],
    terms: list[DictionaryTerm],
    rejected: list[RejectedCandidate],
    index: TermsIndex | None = None,
) -> None:
    doc_dir.mkdir(parents=True, exist_ok=True)
    (doc_dir / "candidates.jsonl").write_text(
        "\n".join(c.model_dump_json() for c in candidates) + ("\n" if candidates else ""),
        encoding="utf-8",
    )
    (doc_dir / "terms.jsonl").write_text(
        "\n".join(t.model_dump_json() for t in terms) + ("\n" if terms else ""),
        encoding="utf-8",
    )
    (doc_dir / "rejected.jsonl").write_text(
        "\n".join(r.model_dump_json() for r in rejected) + ("\n" if rejected else ""),
        encoding="utf-8",
    )
    if index is None:
        index = TermsIndex(
            doc_id=doc_dir.name,
            terms_total=len(terms),
            by_category={},
            by_review_status={},
            source_hashes={},
            generated_at="2026-05-24T12:00:00Z",
            runs=[],
        )
    (doc_dir / "terms_index.json").write_text(
        index.model_dump_json(), encoding="utf-8"
    )


def _run_validator(dict_dir: Path, doc: str | None = None) -> subprocess.CompletedProcess:
    args = [sys.executable, str(VALIDATOR), "--dir", str(dict_dir)]
    if doc:
        args += ["--doc", doc]
    return subprocess.run(args, capture_output=True, text=True, check=False)


def test_validator_passes_on_clean_inputs(tmp_path: Path) -> None:
    cand = _make_candidate()
    term = _make_term(candidate_ids=[cand.candidate_id])
    _write_doc(tmp_path / "BCBS", [cand], [term], [])
    result = _run_validator(tmp_path)
    assert result.returncode == 0, result.stderr
    assert "ok" in result.stdout


def test_validator_rejects_missing_source_quote(tmp_path: Path) -> None:
    cand = _make_candidate()
    term = _make_term(candidate_ids=[cand.candidate_id], quotes=[])
    _write_doc(tmp_path / "BCBS", [cand], [term], [])
    result = _run_validator(tmp_path)
    assert result.returncode == 1
    assert "no source_quotes" in result.stderr


def test_validator_rejects_non_verbatim_quote(tmp_path: Path) -> None:
    cand = _make_candidate(quote="The Expected Shortfall must be calculated daily.")
    term = _make_term(
        candidate_ids=[cand.candidate_id],
        quotes=[
            SourceQuote(
                doc="BCBS",
                node_id="MAR33.1",
                quote="A paraphrased shortfall measure for daily use.",
            )
        ],
    )
    _write_doc(tmp_path / "BCBS", [cand], [term], [])
    result = _run_validator(tmp_path)
    assert result.returncode == 1
    assert "not verbatim" in result.stderr


def test_validator_detects_silent_drop(tmp_path: Path) -> None:
    c1 = _make_candidate(cid="c1")
    c2 = _make_candidate(cid="c2", surface="VaR", node_id="MAR33.2")
    term = _make_term(candidate_ids=["c1"])  # c2 unaccounted for
    _write_doc(tmp_path / "BCBS", [c1, c2], [term], [])
    result = _run_validator(tmp_path)
    assert result.returncode == 1
    assert "silent drop" in result.stderr


def test_validator_accepts_rejection_coverage(tmp_path: Path) -> None:
    c1 = _make_candidate(cid="c1")
    c2 = _make_candidate(cid="c2", surface="VaR", node_id="MAR33.2")
    term = _make_term(candidate_ids=["c1"])
    rejected = [
        RejectedCandidate(candidate_id="c2", surface="VaR", reason="not_a_term")
    ]
    _write_doc(tmp_path / "BCBS", [c1, c2], [term], rejected)
    result = _run_validator(tmp_path)
    assert result.returncode == 0, result.stderr


def test_validator_detects_terms_index_count_mismatch(tmp_path: Path) -> None:
    cand = _make_candidate()
    term = _make_term(candidate_ids=[cand.candidate_id])
    bad_index = TermsIndex(
        doc_id="BCBS",
        terms_total=99,  # wrong on purpose
        by_category={},
        by_review_status={},
        source_hashes={},
        generated_at="2026-05-24T12:00:00Z",
    )
    _write_doc(tmp_path / "BCBS", [cand], [term], [], index=bad_index)
    result = _run_validator(tmp_path)
    assert result.returncode == 1
    assert "terms_total" in result.stderr


def test_validator_reports_missing_terms_file(tmp_path: Path) -> None:
    cand = _make_candidate()
    doc_dir = tmp_path / "BCBS"
    doc_dir.mkdir(parents=True)
    (doc_dir / "candidates.jsonl").write_text(cand.model_dump_json() + "\n", encoding="utf-8")
    result = _run_validator(tmp_path, doc="BCBS")
    assert result.returncode == 1
    assert "no terms.jsonl" in result.stderr


def test_validator_treats_missing_terms_as_pending_when_no_doc(tmp_path: Path) -> None:
    """Without --doc, a missing terms.jsonl is pending (exit 0), not an error."""
    cand = _make_candidate()
    doc_dir = tmp_path / "BCBS"
    doc_dir.mkdir(parents=True)
    (doc_dir / "candidates.jsonl").write_text(cand.model_dump_json() + "\n", encoding="utf-8")
    result = _run_validator(tmp_path)  # no --doc
    assert result.returncode == 0, result.stderr
    assert "pending" in result.stdout
