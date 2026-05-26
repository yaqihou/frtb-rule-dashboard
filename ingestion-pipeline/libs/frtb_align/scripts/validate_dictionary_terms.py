"""Validate Stage B dictionary outputs against the schema and citation rules.

Exits 0 on success, 1 on any violation. Prints a per-doc report.

Checks per doc:
  1. terms.jsonl rows parse against DictionaryTerm.
  2. rejected.jsonl rows parse against RejectedCandidate.
  3. Every DictionaryTerm has at least one SourceQuote.
  4. Every SourceQuote.quote appears verbatim in some Stage A candidate's
     CandidateEvidence (any of context_before/match/after concatenated).
  5. SourceQuote.doc and node_id match a candidate from that doc/node.
  6. The union of (DictionaryTerm.source_candidate_ids) and
     (RejectedCandidate.candidate_id) covers every candidate_id in
     candidates.jsonl (no silent drops, no duplicates).
  7. terms_index.json parses against TermsIndex; terms_total matches row count.

Usage:
    uv run --project ingestion-pipeline/libs/frtb_align python \
        ingestion-pipeline/libs/frtb_align/scripts/validate_dictionary_terms.py \
        [--doc DOC] [--dir data/dictionary]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from frtb_align.common.schema import (
    Candidate,
    DictionaryTerm,
    RejectedCandidate,
    TermsIndex,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_DICT_DIR = REPO_ROOT / "data" / "dictionary"


def _read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out: list[dict] = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError as e:
            raise ValueError(f"{path}:{i}: invalid JSON: {e}") from e
    return out


def _candidate_evidence_corpus(candidates: list[Candidate]) -> dict[tuple[str, str], str]:
    """Map (doc, node_id) -> concatenated evidence text for that pair."""
    corpus: dict[tuple[str, str], list[str]] = {}
    for cand in candidates:
        for ev in cand.evidence:
            key = (ev.doc, ev.node_id)
            corpus.setdefault(key, []).append(
                ev.context_before + ev.context_match + ev.context_after
            )
    return {k: "\n".join(v) for k, v in corpus.items()}


def validate_doc(doc_dir: Path, *, strict_missing: bool = True) -> tuple[list[str], bool]:
    """Return (errors, was_pending).

    `was_pending` is True when terms.jsonl has not been produced yet AND
    `strict_missing` is False — in that case errors is empty and the caller
    should treat the doc as not-yet-extracted rather than as a failure.
    """
    errors: list[str] = []
    doc_id = doc_dir.name

    candidates_path = doc_dir / "candidates.jsonl"
    terms_path = doc_dir / "terms.jsonl"
    rejected_path = doc_dir / "rejected.jsonl"
    index_path = doc_dir / "terms_index.json"

    if not candidates_path.exists():
        return (
            [f"{doc_id}: no candidates.jsonl (run `make dictionary-triage DOC={doc_id}` first)"],
            False,
        )
    if not terms_path.exists():
        msg = f"{doc_id}: no terms.jsonl (Stage B has not produced output)"
        if strict_missing:
            return ([msg], False)
        return ([], True)
    if not rejected_path.exists():
        return ([f"{doc_id}: no rejected.jsonl (required even if empty)"], False)
    if not index_path.exists():
        return ([f"{doc_id}: no terms_index.json"], False)

    # Parse candidates.
    candidates: list[Candidate] = []
    try:
        for i, row in enumerate(_read_jsonl(candidates_path), start=1):
            try:
                candidates.append(Candidate.model_validate(row))
            except ValidationError as e:
                errors.append(
                    f"{doc_id}/candidates.jsonl:{i}: {e.error_count()} validation error(s)"
                )
    except ValueError as e:
        return [str(e)]

    candidate_ids = {c.candidate_id for c in candidates}
    evidence_corpus = _candidate_evidence_corpus(candidates)

    # Parse terms.
    terms: list[DictionaryTerm] = []
    seen_term_ids: set[str] = set()
    try:
        for i, row in enumerate(_read_jsonl(terms_path), start=1):
            try:
                term = DictionaryTerm.model_validate(row)
            except ValidationError as e:
                errors.append(
                    f"{doc_id}/terms.jsonl:{i}: {e.error_count()} validation error(s): {e}"
                )
                continue
            if term.term_id in seen_term_ids:
                errors.append(f"{doc_id}/terms.jsonl:{i}: duplicate term_id {term.term_id}")
            seen_term_ids.add(term.term_id)
            if not term.source_quotes:
                errors.append(
                    f"{doc_id}/terms.jsonl:{i}: term '{term.canonical_term}' has no source_quotes"
                )
            for qi, sq in enumerate(term.source_quotes, start=1):
                key = (sq.doc, sq.node_id)
                if key not in evidence_corpus:
                    errors.append(
                        f"{doc_id}/terms.jsonl:{i}: source_quote #{qi} cites unknown "
                        f"(doc={sq.doc}, node_id={sq.node_id})"
                    )
                    continue
                if sq.quote not in evidence_corpus[key]:
                    errors.append(
                        f"{doc_id}/terms.jsonl:{i}: source_quote #{qi} not verbatim in "
                        f"candidate evidence for {sq.doc}/{sq.node_id}"
                    )
            for cid in term.source_candidate_ids:
                if cid not in candidate_ids:
                    errors.append(
                        f"{doc_id}/terms.jsonl:{i}: source_candidate_id {cid} "
                        f"not in candidates.jsonl"
                    )
            terms.append(term)
    except ValueError as e:
        errors.append(str(e))

    # Parse rejected.
    rejected: list[RejectedCandidate] = []
    try:
        for i, row in enumerate(_read_jsonl(rejected_path), start=1):
            try:
                rej = RejectedCandidate.model_validate(row)
            except ValidationError as e:
                errors.append(f"{doc_id}/rejected.jsonl:{i}: {e}")
                continue
            if rej.candidate_id not in candidate_ids:
                errors.append(
                    f"{doc_id}/rejected.jsonl:{i}: candidate_id {rej.candidate_id} "
                    f"not in candidates.jsonl"
                )
            rejected.append(rej)
    except ValueError as e:
        errors.append(str(e))

    # No-silent-drops check.
    covered = {cid for t in terms for cid in t.source_candidate_ids} | {
        r.candidate_id for r in rejected
    }
    missing = candidate_ids - covered
    extra = covered - candidate_ids
    if missing:
        errors.append(
            f"{doc_id}: {len(missing)} candidate(s) neither promoted nor rejected "
            f"(silent drop): sample={sorted(missing)[:5]}"
        )
    if extra:
        errors.append(
            f"{doc_id}: {len(extra)} unknown candidate id(s) referenced by terms/rejected"
        )

    # Index.
    try:
        index = TermsIndex.model_validate(json.loads(index_path.read_text(encoding="utf-8")))
        if index.terms_total != len(terms):
            errors.append(
                f"{doc_id}/terms_index.json: terms_total={index.terms_total} "
                f"!= terms.jsonl row count={len(terms)}"
            )
        if index.doc_id != doc_id:
            errors.append(
                f"{doc_id}/terms_index.json: doc_id={index.doc_id} does not match directory"
            )
    except (ValidationError, json.JSONDecodeError) as e:
        errors.append(f"{doc_id}/terms_index.json: {e}")

    return (errors, False)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Stage B dictionary outputs.")
    parser.add_argument("--doc", help="Validate a single doc; default = all docs present")
    parser.add_argument("--dir", type=Path, default=DEFAULT_DICT_DIR)
    args = parser.parse_args()

    if not args.dir.exists():
        print(f"dictionary dir {args.dir} does not exist", file=sys.stderr)
        return 1

    if args.doc:
        targets = [args.dir / args.doc]
    else:
        targets = sorted(p for p in args.dir.iterdir() if p.is_dir() and p.name != "cross_doc")

    if not targets:
        print(f"no per-doc dictionary directories under {args.dir}", file=sys.stderr)
        return 1

    # When --doc is not specified, treat a missing terms.jsonl as "not yet
    # extracted" (warning, exit 0) instead of an error. With --doc the user
    # asked about a specific doc, so missing output is an error.
    strict_missing = bool(args.doc)

    total_errors = 0
    pending: list[str] = []
    for doc_dir in targets:
        errors, was_pending = validate_doc(doc_dir, strict_missing=strict_missing)
        if was_pending:
            pending.append(doc_dir.name)
            print(f"pending {doc_dir.name}: Stage B not yet produced")
            continue
        if errors:
            for e in errors:
                print(f"FAIL {e}", file=sys.stderr)
            total_errors += len(errors)
        else:
            print(f"ok   {doc_dir.name}: terms validated")

    if total_errors:
        print(f"\n{total_errors} validation error(s)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
