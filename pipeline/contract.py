"""Shared contract for the CiteTrace pipeline (see docs/contract.md).

Changing anything here needs the whole team's agreement.
The real implementations arrive in cycle 4 (extract, link, validate)
and cycle 5 (check). Until then the backend uses stubs that return
docs/sample_report.json data.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Verdict(str, Enum):
    GREEN = "green"    # Verified
    YELLOW = "yellow"  # Needs review
    RED = "red"        # Not found


@dataclass
class Reference:
    id: str
    raw: str
    title: Optional[str] = None
    authors: list[str] = field(default_factory=list)
    venue: Optional[str] = None
    year: Optional[int] = None
    doi: Optional[str] = None


@dataclass
class Section:
    heading: str
    text: str
    page: int


@dataclass
class Paper:
    title: str
    authors: list[str]
    venue: Optional[str]
    year: Optional[int]
    abstract: str
    sections: list[Section]
    references: list[Reference]


@dataclass
class Citation:
    marker: str            # e.g. "[3]" or "(Smith, 2020)"
    reference_id: str
    sentence: str
    section: str
    page: int


@dataclass
class ValidationResult:
    exists: bool
    matched_record: Optional[dict]
    source_database: Optional[str]   # "crossref" | "openalex" | "semantic_scholar"
    match_score: float               # 0.0 to 1.0


@dataclass
class CheckResult:
    verdict: Verdict
    reason: str
    closest_passage: Optional[str]


def extract(pdf_path: str) -> Paper:
    """PDF file -> Paper. Implemented in cycle 4."""
    raise NotImplementedError


def link(paper: Paper) -> list[Citation]:
    """Paper -> Citations. Implemented in cycle 4."""
    raise NotImplementedError


def validate(reference: Reference) -> ValidationResult:
    """One reference -> ValidationResult. Implemented in cycle 4."""
    raise NotImplementedError


def check(citation: Citation, evidence: str) -> CheckResult:
    """Citation + cited text -> CheckResult. Implemented in cycle 5."""
    raise NotImplementedError