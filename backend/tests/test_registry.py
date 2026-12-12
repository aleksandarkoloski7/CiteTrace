from __future__ import annotations

import pytest
from django.core.exceptions import ImproperlyConfigured

from checks.pipeline.base import Pipeline
from checks.pipeline.contract_adapter import ContractPipeline
from checks.pipeline.registry import get_pipeline
from checks.pipeline.stub import StubPipeline


@pytest.mark.parametrize(("name", "cls"), [("stub", StubPipeline), ("contract", ContractPipeline)])
def test_setting_picks_the_implementation(settings, name, cls):
    settings.PIPELINE_BACKEND = name

    pipeline = get_pipeline()

    assert isinstance(pipeline, cls)
    assert isinstance(pipeline, Pipeline)


def test_unknown_backend_is_a_configuration_error(settings):
    settings.PIPELINE_BACKEND = "magic"

    with pytest.raises(ImproperlyConfigured, match="magic"):
        get_pipeline()


def test_contract_pipeline_calls_pipeline_contract(monkeypatch):
    from pipeline import contract

    monkeypatch.setattr(contract, "extract", lambda path: f"extracted {path}")

    assert ContractPipeline().extract("x.pdf") == "extracted x.pdf"


def test_stub_returns_contract_types(settings):
    from pipeline import contract

    stub = StubPipeline(settings.SAMPLE_REPORT_PATH)
    paper = stub.extract("ignored.pdf")
    citations = stub.link(paper)
    validation = stub.validate(paper.references[0])
    result = stub.check(citations[0], "evidence")

    assert isinstance(paper, contract.Paper)
    assert all(isinstance(r, contract.Reference) for r in paper.references)
    assert all(isinstance(c, contract.Citation) for c in citations)
    assert isinstance(validation, contract.ValidationResult)
    assert isinstance(result, contract.CheckResult)
    assert [r.id for r in paper.references] == ["ref-1", "ref-2", "ref-3"]


def test_stub_step_delay_is_applied(settings, monkeypatch):
    sleeps: list[float] = []
    monkeypatch.setattr("checks.pipeline.stub.time.sleep", sleeps.append)
    settings.STUB_STEP_DELAY = 0.25

    pipeline = get_pipeline("stub")
    pipeline.extract("x.pdf")

    assert sleeps == [0.25]
