from __future__ import annotations

from django.conf import settings
from rest_framework.throttling import ScopedRateThrottle


class UploadRateThrottle(ScopedRateThrottle):
    """Per-IP limit on uploads; the rate comes from settings.UPLOAD_RATE_LIMIT (None = off).

    Read at request time (not import time) so the setting can change in tests.
    """

    def get_rate(self) -> str | None:
        return settings.UPLOAD_RATE_LIMIT
