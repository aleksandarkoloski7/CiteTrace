"""StubPipeline: plays back docs/sample_report.json through the real contract types.

It ignores the PDF and returns the sample paper, so the whole backend (runner, DB,
report, CSV) runs exactly as it will with the real pipeline.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from pipeline.contract import (
    CheckResult,
    Citation,
    Paper,
    Reference,
    Section,
    ValidationResult,
    Verdict,
)


class StubPipeline:
    def __init__(self, sample_path: Path, step_delay: float = 0.0) -> None:
        self._sample: dict[str, Any] = json.loads(Path(sample_path).read_text(encoding="utf-8"))
        self._refs: dict[str, dict[str, Any]] = {r["id"]: r for r in self._sample["references"]}
        self._step_delay = step_delay

    def extract(self, pdf_path: str) -> Paper:
        self._wait()
        paper = self._sample["paper"]
        return Paper(
            title=paper["title"],
            authors=list(paper["authors"]),
            venue=paper.get("venue"),
            year=paper.get("year"),
            abstract=paper["abstract"],
            sections=self._sections(),
            references=[self._reference(ref) for ref in self._sample["references"]],
        )

    def link(self, paper: Paper) -> list[Citation]:
        self._wait()
        return [
            Citation(
                marker=cit["marker"],
                reference_id=ref.id,
                sentence=cit["sentence"],
                section=cit["section"],
                page=cit["page"],
            )
            for ref in paper.references
            for cit in self._refs.get(ref.id, {}).get("citations", [])
        ]

    def validate(self, reference: Reference) -> ValidationResult:
        self._wait()
        ref = self._refs.get(reference.id)
        if ref is None or not ref["validation"]["exists"]:
            score = ref["validation"]["match_score"] if ref else 0.0
            return ValidationResult(
                exists=False, matched_record=None, source_database=None, match_score=score
            )
        return ValidationResult(
            exists=True,
            matched_record=self._matched_record(ref),
            source_database=ref["validation"]["source_database"],
            match_score=ref["validation"]["match_score"],
        )

    def check(self, citation: Citation, evidence: str) -> CheckResult:
        self._wait()
        ref = self._refs.get(citation.reference_id, {})
        for cit in ref.get("citations", []):
            if cit["marker"] == citation.marker and cit["sentence"] == citation.sentence:
                return CheckResult(
                    verdict=Verdict(ref["verdict"]),
                    reason=ref["reason"],
                    closest_passage=cit["closest_passage"],
                )
        return CheckResult(
            verdict=Verdict.YELLOW,
            reason="The stub pipeline has no sample data for this citation.",
            closest_passage=None,
        )

    # --- helpers ------------------------------------------------------------

    def _wait(self) -> None:
        if self._step_delay > 0:
            time.sleep(self._step_delay)

    @staticmethod
    def _reference(ref: dict[str, Any]) -> Reference:
        return Reference(
            id=ref["id"],
            raw=ref["raw"],
            title=ref.get("title"),
            authors=list(ref.get("authors", [])),
            venue=ref.get("venue"),
            year=ref.get("year"),
            doi=ref.get("doi"),
        )

    @staticmethod
    def _matched_record(ref: dict[str, Any]) -> dict[str, Any]:
        # The sample has no stored abstract; the closest passage stands in for it,
        # so the check step has evidence to read.
        passages = [c["closest_passage"] for c in ref["citations"] if c["closest_passage"]]
        return {
            "title": ref.get("title"),
            "authors": ref.get("authors", []),
            "year": ref.get("year"),
            "doi": ref.get("doi"),
            "abstract": " ".join(passages) or None,
        }

    def _sections(self) -> list[Section]:
        sections: dict[str, Section] = {}
        for ref in self._sample["references"]:
            for cit in ref["citations"]:
                section = sections.setdefault(
                    cit["section"], Section(heading=cit["section"], text="", page=cit["page"])
                )
                section.text = f"{section.text} {cit['sentence']}".strip()
        return list(sections.values())
