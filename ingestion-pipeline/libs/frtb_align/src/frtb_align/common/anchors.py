from __future__ import annotations

import re
from dataclasses import dataclass

from frtb_align.common.schema import Scope, UrlGranularity

BCBS_PARAGRAPH_RE = re.compile(r"^paragraph_MAR_(\d+)_\d{8}_(.+)$")
BCBS_REF_RE = re.compile(r"\bMAR\d+\.\d+(?:\.\d+)?\b")
MARKET_RISK_CHAPTERS = {10, 11, 12, 20, 21, 22, 23, 30, 31, 32, 33, 99}
CVA_CHAPTERS = {50}


@dataclass(frozen=True)
class BcbsAnchor:
    raw_anchor: str
    chapter: int
    canonical: str
    is_numbered: bool
    slug: str | None = None


def normalize_bcbs_anchor(raw_anchor: str) -> BcbsAnchor:
    match = BCBS_PARAGRAPH_RE.match(raw_anchor)
    if not match:
        raise ValueError(f"Unsupported BCBS anchor: {raw_anchor}")

    chapter = int(match.group(1))
    suffix = match.group(2)
    numeric = re.fullmatch(r"(\d+)_(\d+)", suffix)
    if numeric:
        canonical = f"MAR{chapter}.{int(numeric.group(2))}"
        return BcbsAnchor(raw_anchor, chapter, canonical, True)

    slug = slugify_anchor_suffix(suffix)
    return BcbsAnchor(raw_anchor, chapter, f"MAR{chapter}#{slug}", False, slug)


def slugify_anchor_suffix(value: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", value).strip("-").lower()
    return slug or "section"


def bcbs_scope(chapter: int) -> Scope:
    if chapter in MARKET_RISK_CHAPTERS:
        return Scope.MARKET_RISK
    if chapter in CVA_CHAPTERS:
        return Scope.CVA
    return Scope.OTHER


def bcbs_url(
    *,
    chapter: int,
    raw_anchor: str | None,
    inforce: str,
    published: str,
) -> str:
    url = (
        f"https://www.bis.org/basel_framework/chapter/MAR/{chapter}.htm"
        f"?inforce={inforce}&published={published}"
    )
    if raw_anchor:
        return f"{url}#{raw_anchor}"
    return url


def bcbs_url_granularity(is_numbered: bool) -> UrlGranularity:
    return UrlGranularity.PARAGRAPH if is_numbered else UrlGranularity.SECTION


def extract_bcbs_cross_refs(text: str) -> list[str]:
    return sorted(set(BCBS_REF_RE.findall(text)))
