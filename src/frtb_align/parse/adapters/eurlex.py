from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from selectolax.parser import HTMLParser
from selectolax.parser import Node as HtmlNode

from frtb_align.common.hashing import sha256_text, stable_content_hash
from frtb_align.common.schema import Node, NodeKind, ParseIndex, Scope, Source, UrlGranularity
from frtb_align.parse.adapters._table import classify_tbl_norm, parse_html_table

PARSER_VERSION = "eurlex.v1"
ARTICLE_ID_RE = re.compile(r"^art_(\d+)([a-z]*)$")
ARTICLE_REF_RE = re.compile(r"\bArticle\s+\d+[a-z]*\b", re.IGNORECASE)


@dataclass(frozen=True)
class EurlexConfig:
    doc_id: str
    source_file: Path
    celex_id: str


@dataclass(frozen=True)
class EurlexParseResult:
    nodes_by_scope: dict[str, list[Node]]
    index: ParseIndex


def parse_file(config: EurlexConfig) -> EurlexParseResult:
    html = config.source_file.read_text(encoding="utf-8")
    parser = HTMLParser(html)
    nodes_by_scope: dict[str, list[Node]] = defaultdict(list)
    chapter_tree: dict[str, Any] = {Scope.MARKET_RISK.value: {"nodes": []}}
    counters: Counter[str] = Counter()

    for article in parser.css("div.eli-subdivision"):
        article_id = article.attributes.get("id") or ""
        if not is_in_scope_article(article_id):
            continue
        article_node = _article_node(config, article, article_id)
        nodes_by_scope[Scope.MARKET_RISK.value].append(article_node)
        counters[Scope.MARKET_RISK.value] += 1
        chapter_tree[Scope.MARKET_RISK.value]["nodes"].append(article_node.node_id)
        for paragraph_node in _paragraph_nodes(config, article, article_node):
            nodes_by_scope[Scope.MARKET_RISK.value].append(paragraph_node)
            counters[Scope.MARKET_RISK.value] += 1
            chapter_tree[Scope.MARKET_RISK.value]["nodes"].append(paragraph_node.node_id)

    hash_manifest = {
        scope: sha256_text("".join(node.hash for node in nodes))
        for scope, nodes in sorted(nodes_by_scope.items())
    }
    index = ParseIndex(
        doc_id=config.doc_id,
        scope_counts=dict(sorted(counters.items())),
        chapter_tree=chapter_tree,
        hash_manifest=hash_manifest,
        parser_version=PARSER_VERSION,
        generated_at=datetime.now(UTC).isoformat(),
    )
    return EurlexParseResult(nodes_by_scope=dict(nodes_by_scope), index=index)


def write_outputs(result: EurlexParseResult, output_dir: Path) -> None:
    from frtb_align.common.io import write_jsonl_atomic

    output_dir.mkdir(parents=True, exist_ok=True)
    for scope, nodes in result.nodes_by_scope.items():
        write_jsonl_atomic(output_dir / f"{scope}.jsonl", nodes)
    index_json = json.dumps(
        result.index.model_dump(mode="json"), ensure_ascii=False, indent=2, sort_keys=True
    )
    (output_dir / "index.json").write_text(index_json + "\n", encoding="utf-8")


def is_in_scope_article(article_id: str) -> bool:
    match = ARTICLE_ID_RE.match(article_id)
    if not match:
        return False
    number = int(match.group(1))
    suffix = match.group(2)
    if number == 325:
        return _in_325_suffix_scope(suffix)
    return 326 <= number <= 377


def clean_html_text(node: HtmlNode | None) -> str:
    if node is None:
        return ""
    return " ".join(node.text(separator=" ").split())


def eurlex_url(config: EurlexConfig, anchor: str) -> str:
    return f"https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:{config.celex_id}#{anchor}"


def _article_node(config: EurlexConfig, article: HtmlNode, article_id: str) -> Node:
    title = clean_html_text(article.css_first(".title-article-norm"))
    subtitle = clean_html_text(article.css_first(".stitle-article-norm"))
    heading = subtitle or title
    text = " ".join(part for part in [title, subtitle] if part)
    node_id = f"EU:{title.replace(' ', '.')}" if title else f"EU:{article_id}"
    return Node(
        doc_id=config.doc_id,
        scope=Scope.MARKET_RISK,
        node_id=node_id,
        path=[config.doc_id, Scope.MARKET_RISK.value, title or article_id],
        node_kind=NodeKind.SECTION,
        heading=heading,
        heading_label=title or article_id,
        text=text,
        cross_refs=extract_article_refs(text),
        source=Source(
            file=str(config.source_file),
            anchor=article_id,
            url=eurlex_url(config, article_id),
            url_granularity=UrlGranularity.SECTION,
        ),
        hash=stable_content_hash(text, article_id),
    )


def _paragraph_nodes(config: EurlexConfig, article: HtmlNode, parent: Node) -> list[Node]:
    nodes: list[Node] = []
    article_id = article.attributes.get("id") or parent.source.anchor
    article_children = [child for child in article.iter() if child.parent == article]
    paragraph_index = 0
    for child in article_children:
        if not _has_class(child, "norm"):
            continue
        text = clean_html_text(child)
        if not text:
            continue
        paragraph_index += 1
        anchor = child.attributes.get("id") or f"{article_id}.{paragraph_index}"
        tables = []
        layout_text: list[str] = []
        for table in child.css("table.tbl-norm"):
            parsed = parse_html_table(table)
            kind = classify_tbl_norm(parsed.rows)
            if kind == "data":
                tables.append(parsed.model_copy(update={"kind": "data"}))
            else:
                layout_text.append(clean_html_text(table))
        if layout_text:
            text = " ".join([text, *layout_text])
        node_id = f"{parent.node_id}:p{paragraph_index}"
        nodes.append(
            Node(
                doc_id=config.doc_id,
                scope=Scope.MARKET_RISK,
                node_id=node_id,
                path=[*parent.path, node_id],
                node_kind=NodeKind.PARAGRAPH,
                heading=parent.heading,
                text=text,
                tables=tables,
                cross_refs=extract_article_refs(text),
                source=Source(
                    file=str(config.source_file),
                    anchor=anchor,
                    url=eurlex_url(config, anchor),
                    url_granularity=UrlGranularity.PARAGRAPH,
                ),
                hash=stable_content_hash(text, [table.rows for table in tables], node_id),
                parent_node_id=parent.node_id,
            )
        )
    return nodes


def _in_325_suffix_scope(suffix: str) -> bool:
    if suffix == "":
        return True
    if len(suffix) == 1:
        return "a" <= suffix <= "z"
    if len(suffix) == 2 and suffix[0] == "a":
        return "a" <= suffix[1] <= "z"
    if len(suffix) == 2 and suffix[0] == "b":
        return "a" <= suffix[1] <= "p"
    return False


def _has_class(node: HtmlNode, class_name: str) -> bool:
    return class_name in (node.attributes.get("class") or "").split()


def extract_article_refs(text: str) -> list[str]:
    return sorted(set(ARTICLE_REF_RE.findall(text)))
