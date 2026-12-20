from __future__ import annotations

import pytest

from checks.models import Check
from checks.pipeline.errors import PipelineError
from checks.pipeline.stub import StubPipeline
from checks.services import runner

from .conftest import uploaded_files

pytestmark = pytest.mark.django_db


class ExplodingPipeline(StubPipeline):
    def __init__(self, sample_path, exc: Exception, step: str) -> None:
        super().__init__(sample_path)
        self._exc = exc
        self._step = step

    def _maybe_fail(self, step: str) -> None:
        if step == self._step:
            raise self._exc

    def extract(self, pdf_path):
        self._maybe_fail("extract")
        return super().extract(pdf_path)

    def validate(self, reference):
        self._maybe_fail("validate")
        return super().validate(reference)


@pytest.fixture
def use_pipeline(monkeypatch, settings):
    def _use(exc: Exception, step: str = "extract") -> None:
        pipeline = ExplodingPipeline(settings.SAMPLE_REPORT_PATH, exc, step)
        monkeypatch.setattr(runner, "get_pipeline", lambda: pipeline)

    return _use


def _upload(api, make_pdf) -> dict:
    response = api.post("/api/checks", {"file": make_pdf()}, format="multipart")
    assert response.status_code == 202
    return api.get(f"/api/checks/{response.json()['check_id']}").json()


def test_pipeline_error_message_is_shown_to_the_user(api, make_pdf, use_pipeline):
    use_pipeline(PipelineError("This PDF looks scanned: no text could be extracted."))

    status = _upload(api, make_pdf)

    assert status["status"] == "failed"
    assert status["error"] == "This PDF looks scanned: no text could be extracted."
    assert status["current_step"] == "extract"


def test_unexpected_error_gives_generic_message_without_traceback(api, make_pdf, use_pipeline):
    use_pipeline(RuntimeError("database password is hunter2"), step="validate")

    status = _upload(api, make_pdf)

    assert status["status"] == "failed"
    assert status["error"] == runner.GENERIC_ERROR
    assert status["current_step"] == "validate"
    assert "hunter2" not in str(status)
    assert "Traceback" not in str(status)


def test_unexpected_error_is_logged_with_traceback(api, make_pdf, use_pipeline, caplog):
    use_pipeline(RuntimeError("boom"))

    _upload(api, make_pdf)

    [record] = [r for r in caplog.records if r.getMessage() == "Check crashed"]
    assert record.exc_info is not None
    assert record.check_id


def test_file_deleted_after_success(api, make_pdf, media_root):
    status = _upload(api, make_pdf)

    assert status["status"] == "done"
    assert uploaded_files(media_root) == []
    assert not Check.objects.get(pk=status["check_id"]).file


@pytest.mark.parametrize("exc", [PipelineError("Nope."), RuntimeError("boom")])
def test_file_deleted_after_failure(api, make_pdf, media_root, use_pipeline, exc):
    use_pipeline(exc)

    status = _upload(api, make_pdf)

    assert status["status"] == "failed"
    assert uploaded_files(media_root) == []
    assert not Check.objects.get(pk=status["check_id"]).file


def test_broken_pipeline_configuration_fails_the_check(api, make_pdf, settings, media_root):
    settings.PIPELINE_BACKEND = "does-not-exist"

    status = _upload(api, make_pdf)

    assert status["status"] == "failed"
    assert status["error"] == runner.GENERIC_ERROR
    assert uploaded_files(media_root) == []


def test_contract_pipeline_not_implemented_yet_fails_cleanly(api, make_pdf, settings):
    settings.PIPELINE_BACKEND = "contract"

    status = _upload(api, make_pdf)

    assert status["status"] == "failed"
    assert status["error"] == "The 'extract' step is not implemented yet."
