from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class FederalRegisterUrlConfig:
    year: str
    month: str
    day: str
    fr_doc_no: str
    slug: str


def federal_register_base_url(config: FederalRegisterUrlConfig) -> str:
    return (
        "https://www.federalregister.gov/documents/"
        f"{config.year}/{config.month}/{config.day}/{config.fr_doc_no}/{config.slug}"
    )


def federal_register_paragraph_url(config: FederalRegisterUrlConfig, paragraph_number: int) -> str:
    return f"{federal_register_base_url(config)}#p-{paragraph_number}"


def federal_register_section_url(config: FederalRegisterUrlConfig, sectno: str) -> str:
    return f"{federal_register_base_url(config)}#{section_fragment(sectno)}"


def section_fragment(sectno: str) -> str:
    normalized = normalize_section_number(sectno)
    normalized = normalized.replace("§", "").replace(".", "-")
    return re.sub(r"[^A-Za-z0-9_-]+", "-", normalized).strip("-").lower()


def normalize_section_number(sectno: str) -> str:
    return " ".join(sectno.replace("\u2009", " ").split()).replace("§ ", "§")
