"""Settings for pytest: the normal settings with deterministic overrides."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "test-only-secret-key")

from config.settings import *  # noqa: F403

CHECK_RUN_MODE = "sync"
PIPELINE_BACKEND = "stub"
STUB_STEP_DELAY = 0.0
UPLOAD_RATE_LIMIT = None  # throttling has its own test
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
LOGGING = build_logging_config("WARNING")  # noqa: F405
# No collected static files in tests.
MIDDLEWARE = [m for m in MIDDLEWARE if "whitenoise" not in m]  # noqa: F405
