from __future__ import annotations

import threading
from datetime import timedelta

import pytest
from django.db import connection, transaction
from django.utils import timezone

from checks.jobs.queue import INTERRUPTED_ERROR, claim_next_job, fail_stale_checks
from checks.models import Check

from .conftest import uploaded_files
from .factories import make_check

pytestmark = pytest.mark.django_db


def _age(check: Check, minutes: int) -> None:
    Check.objects.filter(pk=check.pk).update(created_at=timezone.now() - timedelta(minutes=minutes))


def test_claim_takes_the_oldest_queued_check():
    newer = make_check()
    older = make_check()
    _age(older, 10)
    make_check(status=Check.Status.DONE)

    claimed = claim_next_job()

    assert claimed.pk == older.pk
    older.refresh_from_db()
    assert older.status == Check.Status.RUNNING
    assert older.started_at is not None
    newer.refresh_from_db()
    assert newer.status == Check.Status.QUEUED


def test_two_claims_never_get_the_same_check():
    make_check()
    make_check()

    first, second = claim_next_job(), claim_next_job()

    assert first.pk != second.pk
    assert claim_next_job() is None


def test_claim_on_empty_queue_returns_none():
    make_check(status=Check.Status.RUNNING)

    assert claim_next_job() is None


@pytest.mark.postgres
@pytest.mark.django_db(transaction=True)
def test_locked_check_is_skipped_by_a_concurrent_claim():
    if connection.vendor != "postgresql":
        pytest.skip("SKIP LOCKED needs PostgreSQL")
    locked = make_check()
    _age(locked, 10)
    other = make_check()
    holding, release = threading.Event(), threading.Event()

    def hold_lock() -> None:
        try:
            with transaction.atomic():
                Check.objects.select_for_update().get(pk=locked.pk)
                holding.set()
                release.wait(timeout=10)
        finally:
            connection.close()

    thread = threading.Thread(target=hold_lock)
    thread.start()
    try:
        assert holding.wait(timeout=10)
        claimed = claim_next_job()
    finally:
        release.set()
        thread.join()

    assert claimed.pk == other.pk


def test_stale_running_checks_are_failed(media_root):
    stale = make_check(status=Check.Status.RUNNING, started_at=timezone.now() - timedelta(hours=2))
    fresh = make_check(status=Check.Status.RUNNING, started_at=timezone.now())
    queued = make_check()

    assert fail_stale_checks(older_than_minutes=30) == 1

    stale.refresh_from_db()
    assert stale.status == Check.Status.FAILED
    assert stale.error == INTERRUPTED_ERROR
    assert stale.finished_at is not None
    assert not stale.file
    fresh.refresh_from_db()
    queued.refresh_from_db()
    assert fresh.status == Check.Status.RUNNING
    assert queued.status == Check.Status.QUEUED
    assert len(uploaded_files(media_root)) == 2
