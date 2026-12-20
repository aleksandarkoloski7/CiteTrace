from __future__ import annotations

import pytest
from django.core.cache import cache

from checks.models import Check

from .conftest import uploaded_files

pytestmark = pytest.mark.django_db

URL = "/api/checks"


@pytest.fixture
def worker_mode(settings):
    """Leave the check queued so the stored upload can be inspected."""
    settings.CHECK_RUN_MODE = "worker"


def test_valid_pdf_returns_202_with_check_id(api, make_pdf, worker_mode):
    response = api.post(URL, {"file": make_pdf()}, format="multipart")

    assert response.status_code == 202
    body = response.json()
    check = Check.objects.get(pk=body["check_id"])
    assert body["status"] == "queued"
    assert body["status_url"] == f"http://testserver/api/checks/{check.pk}"
    assert body["report_url"] == f"http://testserver/api/checks/{check.pk}/report"
    assert check.original_filename == "paper.pdf"


def test_file_is_stored_under_a_random_name(api, make_pdf, media_root, worker_mode):
    api.post(URL, {"file": make_pdf(name="My Secret Paper.pdf")}, format="multipart")

    [stored] = uploaded_files(media_root)
    assert "Secret" not in stored.name
    assert stored.suffix == ".pdf"
    assert len(stored.stem) == 32  # uuid4 hex


def test_original_name_keeps_no_path(api, make_pdf, worker_mode):
    response = api.post(URL, {"file": make_pdf(name="../../etc/x.pdf")}, format="multipart")

    assert Check.objects.get(pk=response.json()["check_id"]).original_filename == "x.pdf"


@pytest.mark.parametrize(
    ("name", "content", "content_type", "why"),
    [
        ("paper.pdf", b"hello, I am not a PDF", "application/pdf", "wrong magic bytes"),
        ("notes.txt", b"%PDF-1.4 renamed", "text/plain", "txt file"),
        ("notes.txt", b"%PDF-1.4 renamed", "application/pdf", "wrong extension"),
        ("paper.pdf", b"%PDF-1.4 x", "text/plain", "wrong content type"),
        ("paper.pdf", b"", "application/pdf", "empty file"),
    ],
)
def test_non_pdf_is_rejected(api, make_pdf, name, content, content_type, why):
    file = make_pdf(name=name, content=content, content_type=content_type)
    response = api.post(URL, {"file": file}, format="multipart")

    assert response.status_code == 400, why
    assert response.json()["error"]["code"] in {"invalid_pdf", "invalid_request"}
    assert Check.objects.count() == 0


def test_missing_file_is_rejected(api):
    response = api.post(URL, {}, format="multipart")

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "invalid_request"
    assert "file" in error["message"]


def test_too_large_file_returns_413(api, make_pdf, settings, media_root):
    settings.MAX_UPLOAD_MB = 1
    big = make_pdf(content=b"%PDF-1.4\n" + b"0" * (1024 * 1024))

    response = api.post(URL, {"file": big}, format="multipart")

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "file_too_large"
    assert Check.objects.count() == 0
    assert uploaded_files(media_root) == []


def test_very_large_request_is_rejected_before_parsing(api, make_pdf, settings):
    settings.MAX_UPLOAD_MB = 1
    big = make_pdf(content=b"%PDF-1.4\n" + b"0" * (2 * 1024 * 1024))

    response = api.post(URL, {"file": big}, format="multipart")

    assert response.status_code == 413


def test_uploads_are_throttled_per_ip(api, make_pdf, settings, worker_mode):
    settings.UPLOAD_RATE_LIMIT = "2/minute"
    cache.clear()

    codes = [api.post(URL, {"file": make_pdf()}, format="multipart").status_code for _ in range(3)]

    assert codes == [202, 202, 429]
    cache.clear()


def test_json_body_is_rejected(api):
    response = api.post(URL, {"file": "x"}, format="json")

    assert response.status_code == 415
    assert response.json()["error"]["code"] == "unsupported_media_type"
