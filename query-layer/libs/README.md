# Query Layer Libs

Scaffold for code that lets users query, navigate, and report on parsed data.

Package scaffold:

```text
query_layer/src/query_layer/
query_layer/pyproject.toml
```

Intended future contents:

- Data access helpers over root-level `data/parsed`, `data/enriched`, and
  `data/alignments`.
- Standalone dashboard/report generators.
- Search and retrieval utilities that consume parsed data without reparsing raw
  sources.

No production query library is implemented yet; the first parser-quality
overhaul should clarify the stable parsed-data contract before this layer grows.
