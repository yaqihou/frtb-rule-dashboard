"""Compare stage — EU vs US NPR 2026 market-risk comparison.

This package owns:

- ``schema``: Pydantic models for comparison cards (writer output contract).
- ``taxonomy``: cluster registry forming the spine of the comparison report.
- ``context``: deterministic context bundler that assembles per-cluster
  evidence packs for the writer agent.

The writer itself is agent-driven (OpenCode skill ``frtb-comparison-writer``);
this package never calls an LLM. See ``workspace/2026-05-25-eu-vs-us2026-comparison``.
"""

from __future__ import annotations
