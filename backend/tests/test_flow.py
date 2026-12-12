"""The "Done when": upload -> status -> report, in sync mode with the stub pipeline."""

from __future__ import annotations

import uuid

import jsonschema
import pytest

from checks.models import Check

from .factories import make_check

pytestmark = pytest.mark.django_db


@pytest.fixture
def done_check_id(api, make_pdf) -> str:
    response = api.post("/api/checks", {"file": make_pdf()}, format="multipart")
    assert response.status_code == 202
    return response.json()["check_id"]


def test_status_is_done_after_sync_run(api, done_check_id):
    body = api.get(f"/api/checks/{done_check_id}").json()

    assert body["check_id"] == done_check_id
    assert body["status"] == "done"
    assert body["percentage"] == 100
    assert body["current_step"] == "check"
    assert body["error"] is None
    assert set(body) == {
        "check_id", "status", "percentage", "current_step", "latest_lookups", "error"
    }  # fmt: skip


def test_latest_lookups_are_the_last_five_oldest_first(api, done_check_id):
    lookups = api.get(f"/api/checks/{done_check_id}").json()["latest_lookups"]
    all_events = list(
        Check.objects.get(pk=done_check_id)
        .events.order_by("created_at", "id")
        .values_list("message", flat=True)
    )

    assert len(lookups) == 5
    assert lookups == all_events[-5:]
    assert "OpenAlex: Attention Is All You Need (found)" in all_events
    assert "Lookup: A paper that does not exist (not found)" in all_events


def test_report_validates_against_schema(api, done_check_id, report_schema):
    report = api.get(f"/api/checks/{done_check_id}/report").json()

    jsonschema.validate(instance=report, schema=report_schema)


def test_report_equals_sample_report(api, done_check_id, sample_report):
    report = api.get(f"/api/checks/{done_check_id}/report").json()

    assert report["check_id"] == done_check_id
    assert {**report, "check_id": "demo-0001"} == sample_report


def test_report_before_done_returns_409(api):
    check = make_check(status=Check.Status.RUNNING)

    response = api.get(f"/api/checks/{check.pk}/report")

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "report_not_ready"
    assert "running" in error["message"]


def test_report_of_failed_check_returns_409(api):
    check = make_check(status=Check.Status.FAILED, error="This PDF looks scanned.")

    response = api.get(f"/api/checks/{check.pk}/report")

    assert response.status_code == 409
    assert "scanned" in response.json()["error"]["message"]


@pytest.mark.parametrize("suffix", ["", "/report", "/export.csv"])
@pytest.mark.parametrize("check_id", [str(uuid.uuid4()), "not-a-uuid"])
def test_unknown_check_returns_404(api, check_id, suffix):
    response = api.get(f"/api/checks/{check_id}{suffix}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "check_not_found"


def test_queued_check_status(api, settings, make_pdf):
    settings.CHECK_RUN_MODE = "worker"
    check_id = api.post("/api/checks", {"file": make_pdf()}, format="multipart").json()["check_id"]

    body = api.get(f"/api/checks/{check_id}").json()

    assert body == {
        "check_id": check_id,
        "status": "queued",
        "percentage": 0,
        "current_step": None,
        "latest_lookups": [],
        "error": None,
    }


def test_unknown_url_returns_json_404(client):
    response = client.get("/api/nothing-here")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_health(api):
    response = api.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_openapi_schema_lists_endpoints(api):
    response = api.get("/api/schema/", HTTP_ACCEPT="application/json")

    assert response.status_code == 200
    paths = response.json()["paths"]
    for path in (
        "/api/checks",
        "/api/checks/{check_id}",
        "/api/checks/{check_id}/report",
        "/api/checks/{check_id}/export.csv",
        "/api/health",
    ):
        assert path in paths
