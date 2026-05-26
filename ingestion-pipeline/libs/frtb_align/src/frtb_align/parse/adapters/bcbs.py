from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from html import unescape
from pathlib import Path
from typing import Any, Literal

from selectolax.parser import HTMLParser
from selectolax.parser import Node as HtmlNode

from frtb_align.common.anchors import (
    bcbs_scope,
    bcbs_url,
    bcbs_url_granularity,
    extract_bcbs_cross_refs,
    normalize_bcbs_anchor,
    slugify_anchor_suffix,
)
from frtb_align.common.hashing import sha256_text, stable_content_hash
from frtb_align.common.schema import Footnote, Formula, Node, NodeKind, ParseIndex, Source
from frtb_align.parse.adapters._table import parse_bcbs_table

PARSER_VERSION = "bcbs.v1"


@dataclass(frozen=True)
class BcbsParseResult:
    nodes_by_scope: dict[str, list[Node]]
    index: ParseIndex


@dataclass(frozen=True)
class BcbsConfig:
    doc_id: str
    source_file: Path
    inforce: str
    published: str


@dataclass(frozen=True)
class ChapterContext:
    label: str
    heading: str
    description: str


def parse_file(config: BcbsConfig) -> BcbsParseResult:
    html = config.source_file.read_text(encoding="utf-8")
    parser = HTMLParser(html)
    root = parser.body or parser.root
    if root is None:
        raise ValueError(f"Unable to parse HTML root: {config.source_file}")
    footnote_lookup = _build_footnote_lookup(root)

    nodes_by_scope: dict[str, list[Node]] = defaultdict(list)
    chapter_tree: dict[str, Any] = {}
    active_chapter: ChapterContext | None = None
    active_section_by_chapter: dict[str, str] = {}
    counters: Counter[str] = Counter()

    chapter_nodes = root.css("div.basel_chapter")
    paragraph_groups = root.css("div.basel_paragraphs")
    for chapter_node, paragraph_group in zip(chapter_nodes, paragraph_groups, strict=True):
        active_chapter = _chapter_context(chapter_node)
        chapter_tree.setdefault(
            active_chapter.label,
            {
                "heading": active_chapter.heading,
                "description": active_chapter.description,
                "nodes": [],
            },
        )
        for child in paragraph_group.css("div.basel_paragraph"):
            if not _is_top_level_basel_paragraph(child):
                continue
            anchor_node = child.css_first("a.paragraph_anchor.bcbs_anchor")
            if anchor_node is None:
                continue
            raw_anchor = anchor_node.attributes.get("id") or ""
            if not raw_anchor.startswith("paragraph_MAR_"):
                continue

            anchor = normalize_bcbs_anchor(raw_anchor)
            scope = bcbs_scope(anchor.chapter)
            label = _first_direct_text(child, "title")
            content = _content_node(child)
            heading = _heading_text(content) or active_section_by_chapter.get(active_chapter.label)
            is_section = not anchor.is_numbered
            node_kind = NodeKind.SECTION if is_section else NodeKind.PARAGRAPH
            if is_section:
                heading = _heading_text(content) or _section_heading_from_anchor(raw_anchor)
                active_section_by_chapter[active_chapter.label] = heading

            text, formulas = _content_text_and_formulas(content, child)
            tables = [parse_bcbs_table(table) for table in child.css("table.bcbstable")]
            footnotes = [
                _resolve_footnote(link, footnote_lookup)
                for link in child.css("a.basel_framework_fn")
            ]
            cross_refs = extract_bcbs_cross_refs(text)
            path = ["MAR", active_chapter.label]
            if heading and heading != active_chapter.heading:
                path.append(heading)
            path.append(anchor.canonical)

            node_hash = stable_content_hash(
                text,
                [table.rows for table in tables],
                [formula.content for formula in formulas],
            )
            node = Node(
                doc_id=config.doc_id,
                scope=scope,
                node_id=anchor.canonical,
                path=path,
                node_kind=node_kind,
                heading=heading,
                heading_label=label,
                text=text,
                tables=tables,
                formulas=formulas,
                footnotes=footnotes,
                cross_refs=cross_refs,
                source=Source(
                    file=str(config.source_file),
                    anchor=raw_anchor,
                    url=bcbs_url(
                        chapter=anchor.chapter,
                        raw_anchor=raw_anchor,
                        inforce=config.inforce,
                        published=config.published,
                    ),
                    url_granularity=bcbs_url_granularity(anchor.is_numbered),
                ),
                hash=node_hash,
            )
            nodes_by_scope[scope.value].append(node)
            counters[scope.value] += 1
            tree_node = chapter_tree.setdefault(
                active_chapter.label, {"heading": active_chapter.heading, "nodes": []}
            )
            tree_node["nodes"].append(node.node_id)

            faq_nodes = _faq_nodes(
                config, child, node, active_chapter, len(nodes_by_scope[scope.value])
            )
            for faq_node in faq_nodes:
                nodes_by_scope[scope.value].append(faq_node)
                counters[scope.value] += 1
                chapter_tree[active_chapter.label]["nodes"].append(faq_node.node_id)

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
    return BcbsParseResult(nodes_by_scope=dict(nodes_by_scope), index=index)


def write_outputs(result: BcbsParseResult, output_dir: Path) -> None:
    from frtb_align.common.io import write_jsonl_atomic

    output_dir.mkdir(parents=True, exist_ok=True)
    for scope, nodes in result.nodes_by_scope.items():
        write_jsonl_atomic(output_dir / f"{scope}.jsonl", nodes)
    index_json = json.dumps(
        result.index.model_dump(mode="json"), ensure_ascii=False, indent=2, sort_keys=True
    )
    (output_dir / "index.json").write_text(
        index_json + "\n",
        encoding="utf-8",
    )


def clean_text(node: HtmlNode | None) -> str:
    if node is None:
        return ""
    return _clean_html(node.html or "")


def _clean_html(html: str) -> str:
    html = re.sub(r"<\s*(em|i)\b[^>]*>(.*?)<\s*/\s*\1\s*>", r"*\2*", html, flags=re.I | re.S)
    html = re.sub(r"<\s*br\s*/?\s*>", " ", html, flags=re.I)
    text = HTMLParser(html).text(separator=" ")
    text = unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _content_text_and_formulas(
    content: HtmlNode | None, paragraph: HtmlNode
) -> tuple[str, list[Formula]]:
    """Build ``Node.text`` with inline formula placeholders and the formula list.

    Formulas are emitted in document order as ``[FORMULA:<gid>]`` tokens inside
    the text. ``<gid>`` is the SVG filename stem (e.g. ``MAR21_20220101_7``)
    when available, otherwise an ordinal fallback (``idx0``, ``idx1``, ...).
    This keeps normative sentences readable even when the parser cannot render
    the formula content itself.
    """
    if content is None:
        return "", []

    formula_nodes = _formula_nodes(paragraph)
    content_html = content.html or ""
    formulas: list[Formula] = []
    for ordinal, fnode in enumerate(formula_nodes):
        fhtml = fnode.html or ""
        gid = _formula_gid(fnode, ordinal)
        image_path = _formula_image_path(fnode)
        fmt: Literal["mathml", "image"] = "image" if image_path else "mathml"
        formulas.append(
            Formula(format=fmt, content=fhtml, gid=gid, image_path=image_path)
        )
        if fhtml and fhtml in content_html:
            content_html = content_html.replace(fhtml, f" [FORMULA:{gid}] ", 1)

    text = _clean_html(content_html)
    return text, formulas


def _formula_gid(formula_node: HtmlNode, ordinal: int) -> str:
    src = _formula_src(formula_node)
    if src:
        stem = Path(src).stem
        if stem:
            return stem
    return f"idx{ordinal}"


def _formula_image_path(formula_node: HtmlNode) -> str | None:
    return _formula_src(formula_node)


def _formula_src(formula_node: HtmlNode) -> str | None:
    if formula_node.tag == "img":
        src = formula_node.attributes.get("src")
        return src or None
    img = formula_node.css_first("img")
    if img is not None:
        src = img.attributes.get("src")
        return src or None
    return None


def _chapter_context(node: HtmlNode) -> ChapterContext:
    header = node.css_first(".basel_chapter_header")
    label_node = node.css_first(".basel_label")
    label = clean_text(label_node)
    header_text = clean_text(header)
    heading = header_text.removeprefix(label).strip() if label else header_text
    description = clean_text(node.css_first(".description"))
    return ChapterContext(label=label, heading=heading, description=description)


def _content_node(node: HtmlNode) -> HtmlNode | None:
    for child in node.iter():
        if child.parent == node and _has_classes(child, "content"):
            return child
    wrapped = node.css_first(".bcbstable_wrapper_inner > .content")
    if wrapped is not None:
        return wrapped
    return node.css_first(".content")


def _heading_text(node: HtmlNode | None) -> str | None:
    if node is None:
        return None
    heading = node.css_first("h1,h2,h3,h4,h5,h6")
    text = clean_text(heading)
    return text or None


def _section_heading_from_anchor(raw_anchor: str) -> str:
    suffix = raw_anchor.rsplit("_20230101_", 1)[-1]
    return suffix.replace("_", " ").strip()


def _first_direct_text(node: HtmlNode, class_name: str) -> str | None:
    for child in node.iter():
        if child.parent == node and _has_classes(child, class_name):
            text = clean_text(child)
            return text or None
    return None


def _formula_nodes(node: HtmlNode) -> list[HtmlNode]:
    formulas: list[HtmlNode] = []
    for formula in node.css(".bcbsformula"):
        if _has_formula_ancestor(formula, node):
            continue
        formulas.append(formula)
    return formulas


def _has_formula_ancestor(node: HtmlNode, boundary: HtmlNode) -> bool:
    parent = node.parent
    while parent is not None and parent != boundary:
        if _has_classes(parent, "bcbsformula"):
            return True
        parent = parent.parent
    return False


def _build_footnote_lookup(root: HtmlNode) -> dict[str, str]:
    lookup: dict[str, str] = {}
    for anchor in root.css("a[name],a[id]"):
        name = anchor.attributes.get("name") or anchor.attributes.get("id") or ""
        if not name.startswith("fn_"):
            continue
        parent = anchor.parent
        if parent is not None:
            lookup[name.removeprefix("fn_")] = clean_text(parent)
    return lookup


def _resolve_footnote(link: HtmlNode, lookup: dict[str, str]) -> Footnote:
    raw_name = link.attributes.get("data-name") or link.attributes.get("name", "")
    if raw_name is None:
        raw_name = ""
    footnote_id = raw_name.removeprefix("fna_")
    return Footnote(
        footnote_id=footnote_id,
        marker=clean_text(link),
        text=lookup.get(footnote_id),
        href=link.attributes.get("href"),
    )


def _faq_nodes(
    config: BcbsConfig,
    paragraph_node: HtmlNode,
    parent: Node,
    chapter: ChapterContext,
    offset: int,
) -> list[Node]:
    faqs = [node for node in paragraph_node.css(".faq") if clean_text(node)]
    emitted: list[Node] = []
    for index, faq in enumerate(faqs, start=1):
        text = clean_text(faq)
        raw_anchor = f"{parent.source.anchor}__faq_{index}"
        node_id = f"{parent.node_id}#faq-{index}"
        emitted.append(
            Node(
                doc_id=config.doc_id,
                scope=parent.scope,
                node_id=node_id,
                path=[*parent.path, node_id],
                node_kind=NodeKind.FAQ,
                heading=parent.heading,
                text=text,
                source=Source(
                    file=parent.source.file,
                    anchor=raw_anchor,
                    url=parent.source.url,
                    url_granularity=parent.source.url_granularity,
                ),
                hash=stable_content_hash(text, parent.node_id, offset, chapter.label),
                parent_node_id=parent.node_id,
            )
        )
    return emitted


def _is_top_level_basel_paragraph(node: HtmlNode) -> bool:
    parent = node.parent
    if parent is None:
        return False
    return _has_classes(parent, "basel_paragraphs")


def _has_classes(node: HtmlNode, *classes: str) -> bool:
    class_attr = node.attributes.get("class") or ""
    class_set = set(class_attr.split())
    return all(class_name in class_set for class_name in classes)


def _is_element(node: HtmlNode) -> bool:
    return node.tag is not None and not node.tag.startswith("-")


def make_section_node_id(chapter: int, heading: str) -> str:
    return f"MAR{chapter}#{slugify_anchor_suffix(heading)}"
