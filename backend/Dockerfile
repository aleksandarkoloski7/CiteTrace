# Backend image (API and worker). Build from the repository root, because the backend
# imports pipeline/ and reads docs/sample_report.json:
#   docker build -f backend/Dockerfile .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MEDIA_ROOT=/data/media

RUN useradd --create-home --uid 10001 app

WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

COPY pipeline/ pipeline/
COPY docs/ docs/
COPY backend/ backend/

WORKDIR /app/backend
# Static files for the admin and API docs; the secret is only needed to load settings.
RUN DJANGO_SECRET_KEY=collectstatic-only python manage.py collectstatic --noinput \
    && mkdir -p /data/media \
    && chown app:app /data/media

USER app
EXPOSE 8000

CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", \
     "--access-logfile", "-"]
