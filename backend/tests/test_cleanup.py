from __future__ import annotations

import os
import time
from io import StringIO

import pytest
from django.core.management import call_command

from checks.models import Check

from .conftest import uploaded_files
from .factories import make_check

pytestmark = pytest.mark.django_db


def _orphan(media_root, name: str, age_minutes: int):
    path = media_root / "uploads" / name
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(b"%PDF-1.4")
    old = time.time() - age_minutes * 60
    os.utime(path, (old, old))
    return path


def _make_old(check: Check, age_minutes: int) -> None:
    old = time.time() - age_minutes * 60
    os.utime(check.file.path, (old, old))


def test_removes_only_old_orphans(media_root):
    old_orphan = _orphan(media_root, "old.pdf", 120)
    new_orphan = _orphan(media_root, "new.pdf", 5)
    active = make_check(status=Check.Status.QUEUED)
    _make_old(active, 120)
    out = StringIO()

    call_command("cleanup_uploads", stdout=out)

    remaining = uploaded_files(media_root)
    assert old_orphan not in remaining
    assert new_orphan in remaining
    assert len(remaining) == 2  # new orphan + the active check's file
    assert "Deleted 1 orphaned upload(s)." in out.getvalue()


def test_dry_run_deletes_nothing(media_root):
    _orphan(media_root, "old.pdf", 120)
    out = StringIO()

    call_command("cleanup_uploads", "--dry-run", stdout=out)

    assert len(uploaded_files(media_root)) == 1
    assert "Would delete uploads/old.pdf" in out.getvalue()


def test_no_upload_folder_is_fine(media_root):
    call_command("cleanup_uploads", stdout=StringIO())
