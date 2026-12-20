from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandParser

from checks.services.uploads import cleanup_orphan_uploads


class Command(BaseCommand):
    help = "Delete uploaded PDFs that no queued or running check uses and that are old enough."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--minutes",
            type=int,
            default=settings.ORPHAN_UPLOAD_MINUTES,
            help="Only delete files older than this (default: ORPHAN_UPLOAD_MINUTES).",
        )
        parser.add_argument("--dry-run", action="store_true", help="List, but do not delete.")

    def handle(self, *args: Any, **options: Any) -> None:
        removed = cleanup_orphan_uploads(options["minutes"], dry_run=options["dry_run"])
        verb = "Would delete" if options["dry_run"] else "Deleted"
        for name in removed:
            self.stdout.write(f"{verb} {name}")
        self.stdout.write(self.style.SUCCESS(f"{verb} {len(removed)} orphaned upload(s)."))
