from __future__ import annotations

import re
from typing import Literal

from selectolax.parser import Node as HtmlNode

from frtb_align.common.schema import Table


def parse_bcbs_table(table_node: HtmlNode) -> Table:
    rows: list[list[str]] = []
    for tr in table_node.css("tr"):
        cells = [_cell_text(cell) for cell in tr.css("th,td")]
        if cells:
            rows.append(cells)
    return Table(rows=rows, markdown=render_markdown_table(rows), kind="data")


def parse_html_table(table_node: HtmlNode, kind: Literal["data", "layout"] = "data") -> Table:
    rows: list[list[str]] = []
    for tr in table_node.css("tr"):
        cells = [_cell_text(cell) for cell in tr.css("th,td")]
        if cells:
            rows.append(cells)
    return Table(rows=rows, markdown=render_markdown_table(rows), kind=kind)


def classify_tbl_norm(rows: list[list[str]]) -> Literal["data", "layout"]:
    if len(rows) < 2 or max((len(row) for row in rows), default=0) < 2:
        return "layout"
    populated = [cell for row in rows for cell in row if cell]
    if not populated:
        return "layout"
    short_or_numeric = sum(
        1 for cell in populated if len(cell) <= 40 or any(char.isdigit() for char in cell)
    )
    return "data" if short_or_numeric / len(populated) >= 0.5 else "layout"


def render_markdown_table(rows: list[list[str]]) -> str:
    if not rows:
        return ""
    width = max(len(row) for row in rows)
    padded = [row + [""] * (width - len(row)) for row in rows]
    header = padded[0]
    separator = ["---"] * width
    body = padded[1:]
    md_rows = [header, separator, *body]
    return "\n".join("| " + " | ".join(_escape_md(cell) for cell in row) + " |" for row in md_rows)


def _cell_text(cell: HtmlNode) -> str:
    return re.sub(r"\s+", " ", cell.text(separator=" ")).strip()


def _escape_md(value: str) -> str:
    return value.replace("|", "\\|")
