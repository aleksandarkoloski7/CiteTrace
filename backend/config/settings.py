"""Django settings for the CiteTrace backend.

Every value comes from environment variables (see the root ``.env.example``).
The root ``.env`` is read if it exists; real environment variables win over it.
"""

from __future__ import annotations

from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured

from config import REPO_ROOT
from config.logging import build_logging_config

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
environ.Env.read_env(REPO_ROOT / ".env")

# --- Core -------------------------------------------------------------------

DEBUG: bool = env.bool("DJANGO_DEBUG", default=False)

SECRET_KEY: str = env.str("DJANGO_SECRET_KEY", default="")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is false.")
    SECRET_KEY = "insecure-dev-only-key"  # noqa: S105 - only used with DEBUG=True

ALLOWED_HOSTS: list[str] = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
    "checks",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# --- Database ---------------------------------------------------------------
# DATABASE_URL wins; otherwise the POSTGRES_* variables shared with docker-compose are used.

if env.str("DATABASE_URL", default=""):
    DATABASES = {"default": env.db("DATABASE_URL")}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env.str("POSTGRES_DB", default="citetrace"),
            "USER": env.str("POSTGRES_USER", default="citetrace"),
            "PASSWORD": env.str("POSTGRES_PASSWORD", default=""),
            "HOST": env.str("POSTGRES_HOST", default="localhost"),
            "PORT": env.int("POSTGRES_PORT", default=5432),
        }
    }
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Shared by all gunicorn workers, so the upload rate limit is global, not per process.
# The table is created by `manage.py createcachetable` (done on container start).
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "django_cache",
    }
}

# --- I18N / static / media --------------------------------------------------

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# Uploaded PDFs live here until their check finishes. Never served over HTTP.
# A relative path is taken relative to the repository root.
MEDIA_ROOT = REPO_ROOT / Path(env.str("MEDIA_ROOT", default="backend/media"))

# --- REST framework / OpenAPI / CORS ----------------------------------------

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"]
    + (["rest_framework.renderers.BrowsableAPIRenderer"] if DEBUG else []),
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.MultiPartParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "UNAUTHENTICATED_USER": None,
    "EXCEPTION_HANDLER": "checks.api.exceptions.error_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "CiteTrace API",
    "DESCRIPTION": "Upload a paper, follow the check, read the report. See docs/backend.md.",
    "VERSION": "0.2.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
}

CORS_ALLOWED_ORIGINS: list[str] = env.list(
    "CORS_ALLOWED_ORIGINS", default=["http://localhost:5173"]
)

CSRF_TRUSTED_ORIGINS: list[str] = env.list("CSRF_TRUSTED_ORIGINS", default=[])

# --- CiteTrace --------------------------------------------------------------

# "stub" returns docs/sample_report.json data; "contract" calls pipeline/contract.py.
PIPELINE_BACKEND: str = env.str("PIPELINE_BACKEND", default="stub")
# "worker": checks wait in the DB queue for `manage.py run_worker`.
# "sync": the check runs inside the upload request (tests, quick demos).
CHECK_RUN_MODE: str = env.str("CHECK_RUN_MODE", default="worker")
# Seconds the stub pipeline sleeps per step / per reference, so progress is visible.
STUB_STEP_DELAY: float = env.float("STUB_STEP_DELAY", default=0.0)
MAX_UPLOAD_MB: int = env.int("MAX_UPLOAD_MB", default=20)
# DRF rate string for POST /api/checks per client IP, e.g. "10/minute". Empty disables it.
UPLOAD_RATE_LIMIT: str | None = env.str("UPLOAD_RATE_LIMIT", default="10/minute") or None
SAMPLE_REPORT_PATH = REPO_ROOT / "docs" / "sample_report.json"

# Worker
WORKER_POLL_SECONDS: float = env.float("WORKER_POLL_SECONDS", default=1.0)
# A check still "running" after this long is treated as abandoned on worker start-up.
STALE_CHECK_MINUTES: int = env.int("STALE_CHECK_MINUTES", default=30)
# Uploaded files older than this with no running check are removed by cleanup_uploads.
ORPHAN_UPLOAD_MINUTES: int = env.int("ORPHAN_UPLOAD_MINUTES", default=60)

# Let Django accept the upload; our own check returns a clean 413 above MAX_UPLOAD_MB.
DATA_UPLOAD_MAX_MEMORY_SIZE = 2_621_440
FILE_UPLOAD_MAX_MEMORY_SIZE = 2_621_440

# --- Security (sensible defaults with DEBUG off) ---------------------------

SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
if env.bool("DJANGO_BEHIND_TLS_PROXY", default=False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# --- Logging ----------------------------------------------------------------

LOGGING = build_logging_config(env.str("LOG_LEVEL", default="INFO"))
