"""Dictionary triage (Stage A) and LLM extraction (Stage B, agent-driven).

This package owns only Stage A — deterministic candidate triage. Stage B
(LLM-driven term extraction and review) is performed by the
`frtb-dictionary-extractor` agent using the `frtb-dictionary-extraction`
skill, not by Python code in this package.
"""
