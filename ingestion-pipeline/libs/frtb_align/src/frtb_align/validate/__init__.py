"""Validator stage for compare cards.

Pure-Python, deterministic. Enforces the hard rules declared in the
``frtb-comparison-writer`` SKILL:

1. ``stale_anchor``     — declared anchor missing from the parsed JSONL or
                          ``source_hash`` differs from the parsed node's ``hash``.
2. ``unverified_quote`` — text in ASCII double quotes not present (whitespace-
                          normalised, case-insensitive) in any declared anchor.
3. ``unsupported_claim``— sentence in summaries/differences below the
                          sentence-recall threshold against its side's anchors.
4. ``missing_absence_evidence`` — sentence using absence language without a
                          matching ``provenance.absence_evidence`` entry.

v1 grounding is sentence-recall (``|sentence ∩ anchor| / |sentence|``);
embedding-cosine grounding is deferred. See DR01.
"""
