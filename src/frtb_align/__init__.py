"""frtb_align — deterministic, lexical-only FRTB ingestion pipeline.

This package is INTENTIONALLY LEXICAL AND HARDCODED ONLY. No module in this
package calls any LLM, loads any prompt, or talks to any remote model API.
Parsing, enrichment, lexical alignment, dictionary extraction, and reporting
are all reproducible from inputs alone.

Semantic refinement (LLM-powered enrichment, alignment review, dictionary
review) is performed OUTSIDE this package by an OpenCode agent governed by
`.opencode/agent/frtb-pipeline-orchestrator.md` and the
`frtb-ingestion-pipeline` skill. Agent outputs are written to side-car JSONL
files alongside the deterministic ones and never replace them.

Do not add an LLM client, prompt loader, or model configuration to this
package. The architectural boundary is the point of this design.
"""

from __future__ import annotations


def main() -> None:
    """Console entrypoint placeholder; stage CLIs live under package modules."""
    raise SystemExit("Use make parse, make enrich, make align, make dictionary, or make report.")
