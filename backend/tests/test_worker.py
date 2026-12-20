from __future__ import annotations

import os
import signal
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from checks.jobs.worker import Worker
from checks.models import Check

from .conftest import uploaded_files
from .factories import make_check

pytestmark = pytest.mark.django_db


def test_worker_runs_queued_checks_in_order(media_root):
    first, second = make_check(), make_check()
    Check.objects.filter(pk=first.pk).update(created_at=timezone.now() - timedelta(minutes=1))

    processed = Worker(poll_seconds=0, stale_minutes=30).run(once=True)

    assert processed == 1
    first.refresh_from_db()
    second.refresh_from_db()
    assert first.status == Check.Status.DONE
    assert second.status == Check.Status.QUEUED
    assert len(uploaded_files(media_root)) == 1


def test_run_worker_command_once():
    check = make_check()

    call_command("run_worker", "--once")

    check.refresh_from_db()
    assert check.status == Check.Status.DONE


def test_worker_fails_stale_checks_on_startup():
    stale = make_check(status=Check.Status.RUNNING, started_at=timezone.now() - timedelta(days=1))

    Worker(poll_seconds=0, stale_minutes=30).run(once=True)

    stale.refresh_from_db()
    assert stale.status == Check.Status.FAILED


def test_sigterm_finishes_current_check_then_stops():
    checks = [make_check(), make_check()]
    worker = Worker(poll_seconds=0, stale_minutes=30)
    original_run_once = worker.run_once

    def run_once_then_sigterm() -> bool:
        did_work = original_run_once()
        os.kill(os.getpid(), signal.SIGTERM)  # arrives while "working"
        return did_work

    worker.run_once = run_once_then_sigterm
    previous = signal.getsignal(signal.SIGTERM)
    worker.install_signal_handlers()
    try:
        processed = worker.run()
    finally:
        signal.signal(signal.SIGTERM, previous)
        signal.signal(signal.SIGINT, signal.default_int_handler)

    assert processed == 1
    statuses = sorted(
        Check.objects.filter(pk__in=[c.pk for c in checks]).values_list("status", flat=True)
    )
    assert statuses == ["done", "queued"]
