"""A job queue in PostgreSQL: a queued check *is* a job.

``create_check`` stores a check with status ``queued`` (that is the enqueue). Workers
take jobs with ``claim_next_job``; ``SELECT ... FOR UPDATE SKIP LOCKED`` makes sure two
workers never claim the same check.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from checks.models import Check
from checks.services.uploads import delete_upload

logger = logging.getLogger(__name__)

INTERRUPTED_ERROR = "The check was interrupted before it finished. Please upload the PDF again."


def queued_checks():
    return Check.objects.filter(status=Check.Status.QUEUED).order_by("created_at")


def claim_next_job() -> Check | None:
    """Take the oldest queued check and mark it running, or return None if there is none."""
    with transaction.atomic():
        check = queued_checks().select_for_update(skip_locked=True).first()
        if check is None:
            return None
        check.status = Check.Status.RUNNING
        check.started_at = timezone.now()
        check.save(update_fields=["status", "started_at"])
    logger.info("Claimed check", extra={"check_id": str(check.pk)})
    return check


def fail_stale_checks(older_than_minutes: int) -> int:
    """Mark checks stuck in ``running`` (e.g. their worker was killed) as failed."""
    cutoff = timezone.now() - timedelta(minutes=older_than_minutes)
    stale = list(Check.objects.filter(status=Check.Status.RUNNING, started_at__lt=cutoff))
    failed = 0
    for check in stale:
        updated = Check.objects.filter(pk=check.pk, status=Check.Status.RUNNING).update(
            status=Check.Status.FAILED, error=INTERRUPTED_ERROR, finished_at=timezone.now()
        )
        if updated:
            failed += 1
            logger.warning("Marked stale check as failed", extra={"check_id": str(check.pk)})
            delete_upload(check)
    return failed
