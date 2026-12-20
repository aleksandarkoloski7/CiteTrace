from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandParser

from checks.jobs.worker import Worker


class Command(BaseCommand):
    help = "Process queued checks until SIGTERM/SIGINT (finishes the current check first)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--once", action="store_true", help="Process at most one check, then exit."
        )
        parser.add_argument(
            "--poll",
            type=float,
            default=settings.WORKER_POLL_SECONDS,
            help="Seconds to wait when the queue is empty.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        worker = Worker(poll_seconds=options["poll"], stale_minutes=settings.STALE_CHECK_MINUTES)
        worker.install_signal_handlers()
        worker.run(once=options["once"])
