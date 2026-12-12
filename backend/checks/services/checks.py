"""Use cases behind the API: create a check, read its status, its report and its CSV."""

from __future__ import annotations

import csv
import io
import logging
import uuid
from typing import Any

from django.conf import settings
from django.core.files.uploadedfile import UploadedFile

from checks.models import Check, Reference
from checks.services import report as report_builder
from checks.services.errors import CheckNotFoundError, ReportNotReadyError
from checks.services.runner import run_check
from checks.services.uploads import clean_original_name, random_upload_name, validate_pdf

logger = logging.getLogger(__name__)

LATEST_LOOKUPS = 5

CSV_COLUMNS = (
    "id",
    "title",
    "authors",
    "year",
    "doi",
    "verdict",
    "reason",
    "exists",
    "source_database",
    "match_score",
    "citations",
)
# Cells starting with these are run as formulas by Excel / LibreOffice / Sheets.
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def create_check(upload: UploadedFile) -> Check:
    validate_pdf(upload)
    check = Check(original_filename=clean_original_name(upload.name))
    check.file.save(random_upload_name(), upload, save=False)
    check.save()
    logger.info("Check created", extra={"check_id": str(check.pk), "mode": settings.CHECK_RUN_MODE})

    if settings.CHECK_RUN_MODE == "sync":
        run_check(check)
        check.refresh_from_db()
    return check


def get_check(check_id: str | uuid.UUID) -> Check:
    try:
        return Check.objects.get(pk=uuid.UUID(str(check_id)))
    except (ValueError, Check.DoesNotExist):
        raise CheckNotFoundError(str(check_id)) from None


def get_status(check_id: str | uuid.UUID) -> dict[str, Any]:
    check = get_check(check_id)
    events = list(check.events.order_by("-created_at", "-id")[:LATEST_LOOKUPS])
    return {
        "check_id": str(check.pk),
        "status": check.status,
        "percentage": check.percentage,
        "current_step": check.current_step or None,
        "latest_lookups": [event.message for event in reversed(events)],
        "error": (check.error or None) if check.status == Check.Status.FAILED else None,
    }


def get_finished_check(check_id: str | uuid.UUID) -> Check:
    check = get_check(check_id)
    if check.status == Check.Status.DONE:
        return check
    if check.status == Check.Status.FAILED:
        raise ReportNotReadyError(f"The check failed, so there is no report: {check.error}")
    raise ReportNotReadyError(
        f"The report is not ready yet (status: {check.status}). "
        "Poll GET /api/checks/{id} until status is 'done'."
    )


def build_report(check_id: str | uuid.UUID) -> dict[str, Any]:
    return report_builder.build_report(get_finished_check(check_id))


def export_csv(check_id: str | uuid.UUID) -> tuple[Check, str]:
    """The reference table as CSV text (with a UTF-8 BOM so Excel detects the encoding)."""
    check = get_finished_check(check_id)
    buffer = io.StringIO()
    buffer.write("﻿")
    writer = csv.writer(buffer)
    writer.writerow(CSV_COLUMNS)
    references = check.references.order_by("position").prefetch_related("citations")
    for ref in references:
        writer.writerow([_csv_safe(value) for value in _csv_row(ref)])
    return check, buffer.getvalue()


def _csv_row(ref: Reference) -> list[Any]:
    citations = " | ".join(
        f"{cit.marker} ({cit.section}, p. {cit.page})"
        for cit in sorted(ref.citations.all(), key=lambda c: c.position)
    )
    return [
        ref.ref_id,
        ref.title or "",
        "; ".join(ref.authors or []),
        ref.year if ref.year is not None else "",
        ref.doi or "",
        ref.verdict,
        ref.reason,
        {True: "yes", False: "no"}.get(ref.exists, ""),
        ref.source_database or "",
        ref.match_score if ref.match_score is not None else "",
        citations,
    ]


def _csv_safe(value: Any) -> Any:
    if isinstance(value, str) and value.startswith(FORMULA_PREFIXES):
        return "'" + value
    return value
