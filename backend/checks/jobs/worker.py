"""The worker loop behind ``manage.py run_worker``."""

from __future__ import annotations

import logging
import signal
import threading
from types import FrameType

from django.db import close_old_connections, connection

from checks.jobs.queue import claim_next_job, fail_stale_checks
from checks.services.runner import run_check

logger = logging.getLogger(__name__)


class Worker:
    def __init__(self, poll_seconds: float, stale_minutes: int) -> None:
        self.poll_seconds = poll_seconds
        self.stale_minutes = stale_minutes
        self._stop = threading.Event()

    def install_signal_handlers(self) -> None:
        signal.signal(signal.SIGTERM, self._handle_signal)
        signal.signal(signal.SIGINT, self._handle_signal)

    def stop(self) -> None:
        self._stop.set()

    @property
    def stopping(self) -> bool:
        return self._stop.is_set()

    def run(self, once: bool = False) -> int:
        """Process checks until stopped. Returns how many checks were processed."""
        recovered = fail_stale_checks(self.stale_minutes)
        logger.info("Worker started", extra={"recovered_stale_checks": recovered})
        processed = 0
        while not self.stopping:
            if self.run_once():
                processed += 1
                if once:
                    break
            elif once:
                break
            else:
                self._stop.wait(self.poll_seconds)
        logger.info("Worker stopped", extra={"processed": processed})
        return processed

    def run_once(self) -> bool:
        """Claim and run one check. Returns False when the queue was empty."""
        if not connection.in_atomic_block:  # never drop a connection mid-transaction
            close_old_connections()  # long-running process: drop dead/expired connections
        check = claim_next_job()
        if check is None:
            return False
        run_check(check)
        return True

    def _handle_signal(self, signum: int, frame: FrameType | None) -> None:
        logger.info(
            "Shutdown requested; finishing the current check first",
            extra={"signal": signal.Signals(signum).name},
        )
        self.stop()
