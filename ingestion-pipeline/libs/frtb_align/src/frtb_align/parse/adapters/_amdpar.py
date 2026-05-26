from __future__ import annotations

import re
from enum import StrEnum


class AmdparVerb(StrEnum):
    ADD = "add"
    REVISE = "revise"
    REMOVE = "remove"
    REDESIGNATE = "redesignate"


class AmdparUnsupported(ValueError):
    pass


VERB_RE = re.compile(
    r"\b(add\w*|revis(?:e|ion)\w*|remov\w*|redesignat\w*)\b", re.IGNORECASE
)
NOOP_RE = re.compile(
    r"\b(authority citation|in §|in subpart|in part|in the definition|for purposes of|"
    r"in paragraph|subparts? [A-Z].*amended|amend §)",
    re.IGNORECASE,
)


def detect_amdpar_verbs(text: str) -> set[AmdparVerb]:
    verbs: set[AmdparVerb] = set()
    for match in VERB_RE.finditer(text):
        stem = match.group(1).lower()
        if stem.startswith("add"):
            verbs.add(AmdparVerb.ADD)
        elif stem.startswith("revis"):
            verbs.add(AmdparVerb.REVISE)
        elif stem.startswith("remov"):
            verbs.add(AmdparVerb.REMOVE)
        elif stem.startswith("redesignat"):
            verbs.add(AmdparVerb.REDESIGNATE)
    return verbs


def require_supported_amdpar(text: str) -> set[AmdparVerb]:
    verbs = detect_amdpar_verbs(text)
    if not verbs and not is_noop_instruction(text):
        raise AmdparUnsupported(f"Unsupported AMDPAR instruction: {text[:240]}")
    return verbs


def is_noop_instruction(text: str) -> bool:
    return bool(NOOP_RE.search(text))
