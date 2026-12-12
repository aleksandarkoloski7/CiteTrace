from __future__ import annotations

import csv
import io

import pytest

from checks.models import Check
from checks.services.checks import CSV_COLUMNS

from .factories import make_check, make_citation, make_reference

pytestmark = pytest.mark.django_db


def _rows(content: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(content.decode("utf-8-sig"))))


def test_csv_of_sample_report(api, make_pdf, sample_report):
    check_id = api.post("/api/checks", {"file": make_pdf()}, format="multipart").json()["check_id"]

    response = api.get(f"/api/checks/{check_id}/export.csv")

    assert response.status_code == 200
    assert response["Content-Type"] == "text/csv; charset=utf-8"
    assert response["Content-Disposition"] == (f'attachment; filename="citetrace-{check_id}.csv"')
    assert response.content.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM for Excel
    header, *rows = _rows(response.content)
    assert header == list(CSV_COLUMNS)
    assert [row[0] for row in rows] == [ref["id"] for ref in sample_report["references"]]
    assert [row[5] for row in rows] == [ref["verdict"] for ref in sample_report["references"]]
    first = dict(zip(header, rows[0], strict=True))
    assert first["authors"] == "A. Vaswani; N. Shazeer"
    assert first["exists"] == "yes"
    assert first["match_score"] == "0.97"
    assert first["citations"] == "[1] (Introduction, p. 1)"


def test_csv_escapes_quotes_commas_newlines_and_keeps_unicode(api):
    check = make_check(status=Check.Status.DONE, with_file=False)
    make_reference(check, title='Hello, "world"\nnext line', authors=["Петар Петровски", "Zoë"])

    response = api.get(f"/api/checks/{check.pk}/export.csv")

    _, row = _rows(response.content)
    assert row[1] == 'Hello, "world"\nnext line'
    assert row[2] == "Петар Петровски; Zoë"


@pytest.mark.parametrize("payload", ['=HYPERLINK("x")', "+1+1", "-2+3", "@SUM(A1)", "\tcmd"])
def test_csv_neutralizes_formulas(api, payload):
    check = make_check(status=Check.Status.DONE, with_file=False)
    ref = make_reference(check, title=payload, raw=payload, reason=payload)
    make_citation(ref, marker=payload)

    response = api.get(f"/api/checks/{check.pk}/export.csv")

    _, row = _rows(response.content)
    assert row[1] == "'" + payload
    assert row[6] == "'" + payload
    assert row[10].startswith("'")


def test_csv_before_done_returns_409(api):
    check = make_check(status=Check.Status.QUEUED)

    assert api.get(f"/api/checks/{check.pk}/export.csv").status_code == 409
