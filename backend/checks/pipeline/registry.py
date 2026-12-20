"""Chooses the pipeline implementation from settings.PIPELINE_BACKEND."""

from __future__ import annotations

from collections.abc import Callable

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from checks.pipeline.base import Pipeline
from checks.pipeline.contract_adapter import ContractPipeline
from checks.pipeline.stub import StubPipeline


def _stub() -> Pipeline:
    return StubPipeline(settings.SAMPLE_REPORT_PATH, step_delay=settings.STUB_STEP_DELAY)


PIPELINES: dict[str, Callable[[], Pipeline]] = {
    "stub": _stub,
    "contract": ContractPipeline,
}


def get_pipeline(name: str | None = None) -> Pipeline:
    name = name or settings.PIPELINE_BACKEND
    try:
        factory = PIPELINES[name]
    except KeyError:
        choices = ", ".join(sorted(PIPELINES))
        raise ImproperlyConfigured(
            f"Unknown PIPELINE_BACKEND {name!r}; choose one of: {choices}."
        ) from None
    return factory()
