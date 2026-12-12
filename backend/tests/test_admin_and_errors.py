from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from django.db.utils import OperationalError
from django.urls import reverse

from checks.models import Check

from .factories import make_check, make_citation, make_reference

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_client(client):
    user = get_user_model().objects.create_superuser("admin", "admin@example.com", "pw")
    client.force_login(user)
    return client


def test_admin_pages_render(admin_client):
    check = make_check(status=Check.Status.DONE)
    ref = make_reference(check)
    make_citation(ref)

    for model in ("check", "reference", "citation", "checkevent"):
        assert admin_client.get(reverse(f"admin:checks_{model}_changelist")).status_code == 200
    assert (
        admin_client.get(reverse("admin:checks_check_change", args=[check.pk])).status_code == 200
    )
    assert admin_client.get(reverse("admin:checks_check_add")).status_code == 403


def test_health_reports_database_down(api, monkeypatch):
    def broken_cursor(*args, **kwargs):
        raise OperationalError("connection refused")

    monkeypatch.setattr("checks.api.views.connection.cursor", broken_cursor)

    response = api.get("/api/health")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "database_unavailable"


def test_unexpected_api_error_returns_json_500(api, monkeypatch):
    def explode(check_id):
        raise RuntimeError("secret internals")

    monkeypatch.setattr("checks.services.checks.get_status", explode)

    response = api.get(f"/api/checks/{make_check().pk}")

    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "server_error", "message": "Internal server error."}
    }
