"""The real pipeline: the four functions in pipeline/contract.py (cycles 4 and 5)."""

from __future__ import annotations

from collections.abc import Callable

from checks.pipeline.errors import PipelineError
from pipeline import contract
from pipeline.contract import CheckResult, Citation, Paper, Reference, ValidationResult


def _call[T](step: str, fn: Callable[[], T]) -> T:
    try:
        return fn()
    except NotImplementedError as exc:
        raise PipelineError(f"The '{step}' step is not implemented yet.") from exc


class ContractPipeline:
    """Calls ``pipeline.contract`` at call time, so new implementations are picked up as-is."""

    def extract(self, pdf_path: str) -> Paper:
        return _call("extract", lambda: contract.extract(pdf_path))

    def link(self, paper: Paper) -> list[Citation]:
        return _call("link", lambda: contract.link(paper))

    def validate(self, reference: Reference) -> ValidationResult:
        return _call("validate", lambda: contract.validate(reference))

    def check(self, citation: Citation, evidence: str) -> CheckResult:
        return _call("check", lambda: contract.check(citation, evidence))
