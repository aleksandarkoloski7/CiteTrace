"""Accepting, storing and deleting uploaded PDFs."""

from __future__ import annotations

import logging
import time
import uuid
from pathlib import Path

from django.conf import settings
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import UploadedFile

from checks.models import Check
from checks.services.errors import InvalidUploadError, UploadTooLargeError

logger = logging.getLogger(__name__)

PDF_MAGIC = b"%PDF-"
PDF_CONTENT_TYPES = frozenset({"application/pdf", "application/x-pdf"})
UPLOAD_DIR = "uploads"


def max_upload_bytes() -> int:
    return settings.MAX_UPLOAD_MB * 1024 * 1024


def validate_pdf(upload: UploadedFile) -> None:
    """Accept only real PDFs: extension, declared content type and the file's first bytes."""
    if upload.size is not None and upload.size > max_upload_bytes():
        raise UploadTooLargeError(f"The file is larger than {settings.MAX_UPLOAD_MB} MB.")
    if Path(upload.name or "").suffix.lower() != ".pdf":
        raise InvalidUploadError("Only PDF files are accepted (the file name must end in .pdf).")
    content_type = (upload.content_type or "").split(";")[0].strip().lower()
    if content_type not in PDF_CONTENT_TYPES:
        raise InvalidUploadError("Only PDF files are accepted (content type is not PDF).")
    upload.seek(0)
    head = upload.read(len(PDF_MAGIC))
    upload.seek(0)
    if head != PDF_MAGIC:
        raise InvalidUploadError("The file is not a valid PDF.")


def random_upload_name() -> str:
    """Never the user's file name: it may contain anything."""
    return f"{uuid.uuid4().hex}.pdf"


def clean_original_name(name: str | None) -> str:
    base = Path(name or "upload.pdf").name.replace("\x00", "")
    return base[-255:] or "upload.pdf"


def delete_upload(check: Check) -> None:
    """Remove the stored PDF of a check and clear the field. Safe to call twice."""
    if not check.file:
        return
    name = check.file.name
    try:
        check.file.storage.delete(name)
    except OSError:
        logger.exception("Could not delete upload", extra={"check_id": str(check.pk)})
    Check.objects.filter(pk=check.pk).update(file=None)
    check.file = None
    logger.info("Deleted upload", extra={"check_id": str(check.pk), "file": name})


def cleanup_orphan_uploads(max_age_minutes: int, dry_run: bool = False) -> list[str]:
    """Delete stored PDFs older than ``max_age_minutes`` that no queued/running check uses."""
    if not default_storage.exists(UPLOAD_DIR):
        return []
    active = set(
        Check.objects.filter(status__in=[Check.Status.QUEUED, Check.Status.RUNNING])
        .exclude(file="")
        .exclude(file__isnull=True)
        .values_list("file", flat=True)
    )
    cutoff = time.time() - max_age_minutes * 60
    _, files = default_storage.listdir(UPLOAD_DIR)
    removed = []
    for filename in files:
        name = f"{UPLOAD_DIR}/{filename}"
        if name in active:
            continue
        if default_storage.get_modified_time(name).timestamp() > cutoff:
            continue
        if not dry_run:
            default_storage.delete(name)
        removed.append(name)
    return removed
