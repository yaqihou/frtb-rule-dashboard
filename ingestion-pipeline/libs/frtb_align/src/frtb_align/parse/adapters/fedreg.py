from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lxml import etree
from lxml.etree import _Element
from selectolax.parser import HTMLParser

from frtb_align.common.hashing import sha256_text, stable_content_hash
from frtb_align.common.schema import (
    Formula,
    Node,
    NodeKind,
    ParseIndex,
    Scope,
    Source,
    UrlGranularity,
)
from frtb_align.parse.adapters._amdpar import require_supported_amdpar
from frtb_align.parse.adapters._fedreg_url import (
    FederalRegisterUrlConfig,
    federal_register_paragraph_url,
    federal_register_section_url,
    normalize_section_number,
)

PARSER_VERSION = "fedreg.v1"
SECTION_REF_RE = re.compile(r"§\s*(?:__|\d+)\.\d+[a-z]?", re.IGNORECASE)
MARKET_RISK_SECTIONS = set(range(201, 218))
CVA_SECTIONS = set(range(220, 226))


@dataclass(frozen=True)
class FedregConfig:
    doc_id: str
    source_file: Path
    url: FederalRegisterUrlConfig
    html_file: Path | None = None
    html_assets_dir: Path | None = None


@dataclass(frozen=True)
class FedregParseResult:
    nodes_by_scope: dict[str, list[Node]]
    index: ParseIndex


def parse_file(config: FedregConfig) -> FedregParseResult:
    root = etree.parse(str(config.source_file)).getroot()
    paragraph_ordinals = _text_block_ordinals(root)
    image_paths = _html_image_paths(config)
    nodes_by_scope: dict[str, list[Node]] = defaultdict(list)
    chapter_tree: dict[str, Any] = {}
    counters: Counter[str] = Counter()

    _validate_amdpars(root)
    _parse_commentary(config, root, paragraph_ordinals, nodes_by_scope, chapter_tree, counters)
    target_sections = _parse_rule(
        config, root, paragraph_ordinals, image_paths, nodes_by_scope, chapter_tree, counters
    )
    _parse_other_sections(
        config, root, target_sections, paragraph_ordinals, nodes_by_scope, chapter_tree, counters
    )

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
    return FedregParseResult(nodes_by_scope=dict(nodes_by_scope), index=index)


def write_outputs(result: FedregParseResult, output_dir: Path) -> None:
    from frtb_align.common.io import write_jsonl_atomic

    output_dir.mkdir(parents=True, exist_ok=True)
    for scope, nodes in result.nodes_by_scope.items():
        write_jsonl_atomic(output_dir / f"{scope}.jsonl", nodes)
    index_json = json.dumps(
        result.index.model_dump(mode="json"), ensure_ascii=False, indent=2, sort_keys=True
    )
    (output_dir / "index.json").write_text(index_json + "\n", encoding="utf-8")


def clean_xml_text(element: _Element | None) -> str:
    if element is None:
        return ""
    text = " ".join(str(part) for part in element.itertext())
    return " ".join(text.split())


def _parse_commentary(
    config: FedregConfig,
    root: _Element,
    paragraph_ordinals: dict[_Element, int],
    nodes_by_scope: dict[str, list[Node]],
    chapter_tree: dict[str, Any],
    counters: Counter[str],
) -> None:
    suplinf = root.find("SUPLINF")
    if suplinf is None:
        return

    active_section: Node | None = None
    section_index = 0
    paragraph_index = 0
    for child in suplinf:
        is_common_rule = (
            child.tag == "HD"
            and child.get("SOURCE") == "HED"
            and clean_xml_text(child) == "Text of Common Rule"
        )
        if is_common_rule:
            break
        if child.tag == "HD" and child.get("SOURCE") == "HD1":
            heading = clean_xml_text(child)
            section_index += 1
            paragraph_index = 0
            node_id = f"{config.doc_id}:commentary:{section_index}"
            active_section = Node(
                doc_id=config.doc_id,
                scope=Scope.COMMENTARY,
                node_id=node_id,
                path=[config.doc_id, "commentary", heading],
                node_kind=NodeKind.SECTION,
                heading=heading,
                text=heading,
                cross_refs=extract_section_refs(heading),
                source=Source(
                    file=str(config.source_file),
                    anchor=node_id,
                    url=federal_register_section_url(config.url, node_id),
                    url_granularity=UrlGranularity.SECTION,
                ),
                hash=stable_content_hash(heading, node_id),
            )
            nodes_by_scope[Scope.COMMENTARY.value].append(active_section)
            counters[Scope.COMMENTARY.value] += 1
            chapter_tree.setdefault("commentary", {"nodes": []})["nodes"].append(node_id)
            continue
        if active_section is not None and child.tag == "P":
            text = clean_xml_text(child)
            if not text:
                continue
            paragraph_index += 1
            ordinal = paragraph_ordinals[child]
            node_id = f"{active_section.node_id}:p{paragraph_index}"
            node = _paragraph_node(
                config=config,
                scope=Scope.COMMENTARY,
                node_id=node_id,
                parent_node_id=active_section.node_id,
                path=[*active_section.path, node_id],
                heading=active_section.heading,
                text=text,
                paragraph_ordinal=ordinal,
            )
            nodes_by_scope[Scope.COMMENTARY.value].append(node)
            counters[Scope.COMMENTARY.value] += 1
            chapter_tree["commentary"]["nodes"].append(node_id)


def _parse_rule(
    config: FedregConfig,
    root: _Element,
    paragraph_ordinals: dict[_Element, int],
    image_paths: dict[str, str],
    nodes_by_scope: dict[str, list[Node]],
    chapter_tree: dict[str, Any],
    counters: Counter[str],
) -> set[_Element]:
    target_sections = _target_sections(root)
    if not target_sections:
        raise ValueError("Could not find Federal Register common-rule Subpart F sections")

    for section in target_sections:
        _parse_rule_section(
            config, section, paragraph_ordinals, image_paths, nodes_by_scope, chapter_tree, counters
        )
    return set(target_sections)


def _parse_rule_section(
    config: FedregConfig,
    section: _Element,
    paragraph_ordinals: dict[_Element, int],
    image_paths: dict[str, str],
    nodes_by_scope: dict[str, list[Node]],
    chapter_tree: dict[str, Any],
    counters: Counter[str],
) -> None:
    sectno = normalize_section_number(clean_xml_text(section.find("SECTNO")))
    subject = clean_xml_text(section.find("SUBJECT"))
    section_number = _section_number(sectno)
    scope = _section_scope(section_number)
    section_id = fedreg_section_id(config.doc_id, sectno)
    heading = f"{sectno} {subject}".strip()
    section_node = Node(
        doc_id=config.doc_id,
        scope=scope,
        node_id=section_id,
        path=[config.doc_id, scope.value, sectno],
        node_kind=NodeKind.SECTION,
        heading=subject or sectno,
        heading_label=sectno,
        text=heading,
        cross_refs=extract_section_refs(heading),
        source=Source(
            file=str(config.source_file),
            anchor=sectno,
            url=federal_register_section_url(config.url, sectno),
            url_granularity=UrlGranularity.SECTION,
        ),
        hash=stable_content_hash(heading, section_id),
    )
    nodes_by_scope[scope.value].append(section_node)
    counters[scope.value] += 1
    chapter_tree.setdefault(scope.value, {"nodes": []})["nodes"].append(section_id)

    paragraph_index = 0
    formula_index = 0
    for child in section:
        if child.tag in {"SECTNO", "SUBJECT", "HD", "AMDPAR"}:
            continue
        paragraph_elements = [child] if child.tag in {"P", "FP"} else child.findall(".//P")
        for paragraph in paragraph_elements:
            text = clean_xml_text(paragraph)
            if not text:
                continue
            paragraph_index += 1
            ordinal = paragraph_ordinals[paragraph]
            node_id = f"{section_id}:p{paragraph_index}"
            node = _paragraph_node(
                config=config,
                scope=scope,
                node_id=node_id,
                parent_node_id=section_id,
                path=[config.doc_id, scope.value, sectno, node_id],
                heading=subject or sectno,
                text=text,
                paragraph_ordinal=ordinal,
            )
            nodes_by_scope[scope.value].append(node)
            counters[scope.value] += 1
            chapter_tree[scope.value]["nodes"].append(node_id)
        gph_elements = [child] if child.tag == "GPH" else child.findall(".//GPH")
        for gph in gph_elements:
            gid = clean_xml_text(gph.find("GID"))
            if not gid:
                continue
            formula_index += 1
            node_id = f"{section_id}:formula{formula_index}"
            node = Node(
                doc_id=config.doc_id,
                scope=scope,
                node_id=node_id,
                path=[config.doc_id, scope.value, sectno, node_id],
                node_kind=NodeKind.FORMULA,
                heading=subject or sectno,
                text="",
                formulas=[Formula(format="image", gid=gid, image_path=image_paths.get(gid))],
                source=Source(
                    file=str(config.source_file),
                    anchor=gid,
                    url=federal_register_section_url(config.url, sectno),
                    url_granularity=UrlGranularity.SECTION,
                ),
                hash=stable_content_hash(gid, node_id),
                parent_node_id=section_id,
            )
            nodes_by_scope[scope.value].append(node)
            counters[scope.value] += 1
            chapter_tree[scope.value]["nodes"].append(node_id)


def _parse_other_sections(
    config: FedregConfig,
    root: _Element,
    target_sections: set[_Element],
    paragraph_ordinals: dict[_Element, int],
    nodes_by_scope: dict[str, list[Node]],
    chapter_tree: dict[str, Any],
    counters: Counter[str],
) -> None:
    for index, section in enumerate(root.findall(".//SECTION"), start=1):
        if section in target_sections:
            continue
        sectno = normalize_section_number(clean_xml_text(section.find("SECTNO")))
        subject = clean_xml_text(section.find("SUBJECT"))
        if not sectno and not subject:
            continue
        first_paragraph = section.find("P")
        text = clean_xml_text(first_paragraph)[:280]
        node_id = fedreg_section_id(config.doc_id, sectno or f"other-{index}")
        heading = f"{sectno} {subject}".strip()
        paragraph_ordinal = (
            paragraph_ordinals.get(first_paragraph) if first_paragraph is not None else None
        )
        url = (
            federal_register_paragraph_url(config.url, paragraph_ordinal)
            if paragraph_ordinal is not None
            else federal_register_section_url(config.url, sectno or node_id)
        )
        node = Node(
            doc_id=config.doc_id,
            scope=Scope.OTHER,
            node_id=node_id,
            path=[config.doc_id, Scope.OTHER.value, sectno or node_id],
            node_kind=NodeKind.SECTION,
            heading=subject or sectno,
            heading_label=sectno or None,
            text=text or heading,
            cross_refs=extract_section_refs(text),
            source=Source(
                file=str(config.source_file),
                anchor=sectno or node_id,
                url=url,
                url_granularity=(
                    UrlGranularity.PARAGRAPH
                    if paragraph_ordinal is not None
                    else UrlGranularity.SECTION
                ),
            ),
            hash=stable_content_hash(text, heading, node_id),
        )
        nodes_by_scope[Scope.OTHER.value].append(node)
        counters[Scope.OTHER.value] += 1
        chapter_tree.setdefault(Scope.OTHER.value, {"nodes": []})["nodes"].append(node_id)


def _paragraph_node(
    *,
    config: FedregConfig,
    scope: Scope,
    node_id: str,
    parent_node_id: str,
    path: list[str],
    heading: str | None,
    text: str,
    paragraph_ordinal: int,
) -> Node:
    return Node(
        doc_id=config.doc_id,
        scope=scope,
        node_id=node_id,
        path=path,
        node_kind=NodeKind.PARAGRAPH,
        heading=heading,
        text=text,
        cross_refs=extract_section_refs(text),
        source=Source(
            file=str(config.source_file),
            anchor=f"p-{paragraph_ordinal}",
            url=federal_register_paragraph_url(config.url, paragraph_ordinal),
            url_granularity=UrlGranularity.PARAGRAPH,
        ),
        hash=stable_content_hash(text, node_id),
        parent_node_id=parent_node_id,
    )


def _target_sections(root: _Element) -> list[_Element]:
    for subpart in root.findall(".//SUBPART"):
        heading = clean_xml_text(subpart.find("HD"))
        has_common_rule_sections = bool(subpart.findall("SECTION"))
        if heading.startswith("Subpart F—Risk-Weighted Assets") and has_common_rule_sections:
            return list(subpart.findall("SECTION"))

    suplinf = root.find("SUPLINF")
    if suplinf is None:
        return []
    in_subpart = False
    sections: list[_Element] = []
    for child in suplinf:
        if child.tag == "HD":
            heading = clean_xml_text(child)
            if heading.lower().startswith("subpart f—risk-weighted assets"):
                in_subpart = True
                continue
            if in_subpart and heading.startswith("Subpart ") and "Risk" not in heading:
                break
            if in_subpart and heading.startswith("§"):
                sections.append(_section_from_flat_heading(child))
                continue
        elif in_subpart and sections and child.tag in {"P", "FP", "GPH", "EXTRACT"}:
            sections[-1].append(child)
    return sections


def _section_from_flat_heading(heading: _Element) -> _Element:
    text = clean_xml_text(heading)
    match = re.match(r"(§\s*__\.\d+)\s*(.*)", text)
    section = etree.Element("SECTION")
    sectno = etree.SubElement(section, "SECTNO")
    subject = etree.SubElement(section, "SUBJECT")
    if match:
        sectno.text = match.group(1)
        subject.text = match.group(2).strip(" .")
    else:
        sectno.text = text
        subject.text = ""
    return section


def _text_block_ordinals(root: _Element) -> dict[_Element, int]:
    blocks = [element for element in root.iter() if element.tag in {"P", "FP"}]
    return {paragraph: index for index, paragraph in enumerate(blocks, start=1)}


def _validate_amdpars(root: _Element) -> None:
    for amdpar in root.findall(".//AMDPAR"):
        require_supported_amdpar(clean_xml_text(amdpar))


def _html_image_paths(config: FedregConfig) -> dict[str, str]:
    if config.html_file is None or config.html_assets_dir is None:
        return {}
    html = config.html_file.read_text(encoding="utf-8")
    parser = HTMLParser(html)
    paths: dict[str, str] = {}
    for link in parser.css("p.document-graphic a.document-graphic-link"):
        href = link.attributes.get("href") or ""
        match = re.search(r"(EP\d+MR\d+\.\d+)_original_size\.png", href)
        if match:
            gid = match.group(1)
            paths[gid] = str(config.html_assets_dir / f"{gid}_original_size.png")
    return paths


def _section_scope(section_number: int | None) -> Scope:
    if section_number in MARKET_RISK_SECTIONS:
        return Scope.MARKET_RISK
    if section_number in CVA_SECTIONS:
        return Scope.CVA
    return Scope.OTHER


def _section_number(sectno: str) -> int | None:
    match = re.search(r"\.(\d+)", sectno)
    return int(match.group(1)) if match else None


def fedreg_section_id(doc_id: str, sectno: str) -> str:
    normalized = normalize_section_number(sectno).replace(" ", "")
    normalized = normalized.replace("§", "§")
    return f"{doc_id}:{normalized}"


def extract_section_refs(text: str) -> list[str]:
    refs = {normalize_section_number(match.group(0)) for match in SECTION_REF_RE.finditer(text)}
    return sorted(refs)
