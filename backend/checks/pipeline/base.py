"""The interface the runner depends on. Shapes come from pipeline/contract.py."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pipeline.contract import CheckResult, Citation, Paper, Reference, ValidationResult


@runtime_checkable
class Pipeline(Protocol):
    def extract(self, pdf_path: str) -> Paper: ...

    def link(self, paper: Paper) -> list[Citation]: ...

    def validate(self, reference: Reference) -> ValidationResult: ...

    def check(self, citation: Citation, evidence: str) -> CheckResult: ...
