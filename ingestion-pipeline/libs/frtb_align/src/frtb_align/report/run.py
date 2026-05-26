from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import click
from jinja2 import Template

from frtb_align.common.io import read_yaml_config
from frtb_align.common.logging import configure_logging, stage_timer

REPORT_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>FRTB Alignment Pipeline Report</title>
<style>
body{font-family:system-ui,sans-serif;margin:2rem;line-height:1.4}
table{border-collapse:collapse;width:100%;margin:1rem 0}
td,th{border:1px solid #ddd;padding:.4rem;text-align:left}
th{background:#f6f6f6}
</style>
</head>
<body>
<h1>FRTB Alignment Pipeline Report</h1>
<p>Generated at {{ generated_at }}.</p>
<h2>Parsed Outputs</h2>
<table>
<tr><th>Document</th><th>Scope Counts</th></tr>
{% for row in parsed %}
<tr><td>{{ row.doc }}</td><td><code>{{ row.counts }}</code></td></tr>
{% endfor %}
</table>
<h2>Enriched Outputs</h2>
<table>
<tr><th>Document</th><th>Scope Counts</th><th>Cache Hit Rate</th></tr>
{% for row in enriched %}
<tr>
<td>{{ row.doc }}</td><td><code>{{ row.counts }}</code></td>
<td>{{ row.cache_hit_rate }}</td>
</tr>
{% endfor %}
</table>
<h2>Alignments</h2>
<table>
<tr><th>Pair</th><th>Records</th></tr>
{% for row in alignments %}
<tr><td>{{ row.pair }}</td><td>{{ row.records }}</td></tr>
{% endfor %}
</table>
<h2>Dictionary</h2>
<p>{{ dictionary.status }}</p>
{% if dictionary.per_doc %}
<h3>Per-doc Stage B output</h3>
<table>
<tr><th>Document</th><th>Terms</th><th>By category</th><th>By review status</th></tr>
{% for row in dictionary.per_doc %}
<tr><td>{{ row.doc }}</td><td>{{ row.terms_total }}</td>
<td><code>{{ row.by_category }}</code></td>
<td><code>{{ row.by_review_status }}</code></td></tr>
{% endfor %}
</table>
{% endif %}
{% if dictionary.cross_doc %}
<h3>Cross-doc merged dictionary</h3>
<p>{{ dictionary.cross_doc.terms_total }} merged terms.
By doc count: <code>{{ dictionary.cross_doc.by_doc_count }}</code>.
By category: <code>{{ dictionary.cross_doc.by_category }}</code>.
By review status: <code>{{ dictionary.cross_doc.by_review_status }}</code>.</p>
{% endif %}
</body></html>
"""


@click.command()
def main() -> None:
    run_id = configure_logging()
    config = read_yaml_config(Path("ingestion-pipeline/libs/frtb_align/config/pipeline.yaml"))
    paths = config["paths"]
    if not isinstance(paths, dict):
        raise TypeError("paths config must be a mapping")
    with stage_timer("report", run_id=run_id):
        report_path = build_report(paths)
    click.echo(f"report written: {report_path}")


def build_report(paths: dict[str, Any]) -> Path:
    reports_dir = Path(str(paths["reports_dir"]))
    payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "parsed": _stage_rows(Path(str(paths["parsed_dir"]))),
        "enriched": _stage_rows(Path(str(paths["enriched_dir"]))),
        "alignments": _alignment_rows(Path(str(paths["alignments_dir"]))),
        "dictionary": _dictionary_summary(Path(str(paths["dictionary_dir"]))),
    }
    reports_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    html_path = reports_dir / f"run_{timestamp}.html"
    html_path.write_text(Template(REPORT_TEMPLATE).render(**payload), encoding="utf-8")
    latest_html = html_path.read_text(encoding="utf-8")
    (reports_dir / "latest.html").write_text(latest_html, encoding="utf-8")
    return html_path


def _stage_rows(root: Path) -> list[dict[str, Any]]:
    if not root.exists():
        return []
    rows: list[dict[str, Any]] = []
    for doc_dir in sorted(path for path in root.iterdir() if path.is_dir()):
        index_path = doc_dir / "index.json"
        if not index_path.exists():
            continue
        index = json.loads(index_path.read_text(encoding="utf-8"))
        rows.append(
            {
                "doc": doc_dir.name,
                "counts": index.get("scope_counts", {}),
                "cache_hit_rate": index.get("cache_hit_rate", ""),
            }
        )
    return rows


def _alignment_rows(root: Path) -> list[dict[str, Any]]:
    if not root.exists():
        return []
    rows: list[dict[str, Any]] = []
    for path in sorted(root.glob("*.jsonl")):
        rows.append({"pair": path.stem, "records": sum(1 for _line in path.open(encoding="utf-8"))})
    return rows


def _dictionary_summary(root: Path) -> dict[str, Any]:
    # The regex dictionary stage was retired in sprint
    # 2026-05-24-llm-dictionary-extraction. The replacement (triage
    # candidates + agent-extracted terms + cross-doc merge) is the live
    # pipeline.
    if not root.exists():
        return {"status": "pending (regex stage retired; triage + LLM stage in progress)"}

    per_doc: list[dict[str, Any]] = []
    for doc_dir in sorted(p for p in root.iterdir() if p.is_dir() and p.name != "cross_doc"):
        idx_path = doc_dir / "terms_index.json"
        if not idx_path.exists():
            continue
        payload = json.loads(idx_path.read_text(encoding="utf-8"))
        per_doc.append(
            {
                "doc": doc_dir.name,
                "terms_total": payload.get("terms_total", 0),
                "by_category": payload.get("by_category", {}),
                "by_review_status": payload.get("by_review_status", {}),
            }
        )

    cross_doc_payload: dict[str, Any] | None = None
    cross_doc_index = root / "cross_doc" / "terms_index.json"
    if cross_doc_index.exists():
        cross_doc_payload = json.loads(cross_doc_index.read_text(encoding="utf-8"))

    if per_doc or cross_doc_payload:
        status = "ok (Stage A triage + Stage B extraction + Stage C merge)"
    else:
        # Legacy fallbacks (single combined terms_index.json or triage only)
        legacy_index = root / "terms_index.json"
        if legacy_index.exists():
            payload = json.loads(legacy_index.read_text(encoding="utf-8"))
            return {"status": "ok (legacy single-doc)", **payload}
        candidates_index = root / "candidates_index.json"
        if candidates_index.exists():
            payload = json.loads(candidates_index.read_text(encoding="utf-8"))
            return {"status": "triage only (terms.jsonl not yet produced)", **payload}
        return {"status": "pending"}

    return {"status": status, "per_doc": per_doc, "cross_doc": cross_doc_payload}


if __name__ == "__main__":
    main()
