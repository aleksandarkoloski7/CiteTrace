# CiteTrace 

Detecting unreliable references and unsupported claims in academic papers.
Upload a PDF; every citation gets a verdict: **green** (verified), **yellow** (needs review) or **red** (not found).

> Student team project. Results are indicators, not accusations.

## Repository layout

```
backend/    Django + DRF API (cycle 2)
frontend/   React + Vite + TypeScript + Tailwind (cycle 3)
pipeline/   extract, link, validate, check (cycles 4-5); contract.py defines the shapes
docs/       shared contract, report schema, sample report, backend guide, working rules
scripts/    smoke_test.sh (end-to-end check of the backend)
tests/      repo-level tests run by CI
```

## Setup

Requirements: Docker with Compose v2, Python 3.12+.

```bash
git clone <repo-url> citetrace && cd citetrace
cp .env.example .env          # then edit the values
docker compose up -d          # PostgreSQL on :5432, GROBID on :8070
docker compose ps             # wait until both services are "healthy"
```

GROBID needs about a minute on first start. Check it with:

```bash
curl http://localhost:8070/api/isalive    # prints: true
```

Stop everything with `docker compose down` (add `-v` to also delete the database volume).

## Backend

Django + DRF API with a PostgreSQL-backed job queue. The pipeline steps are stubs that return the
sample report until cycles 4–5.

```bash
docker compose up -d --build db backend worker
scripts/smoke_test.sh          # upload -> status -> report -> CSV
```

API docs at <http://localhost:8000/api/docs/>. Endpoints, architecture, configuration and how to
plug in the real pipeline: [docs/backend.md](docs/backend.md).

## Tests

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt -r backend/requirements.txt
docker compose up -d db          # backend tests need PostgreSQL
pytest                           # repo tests
(cd backend && pytest)           # backend tests
ruff check . && ruff format --check .
```

CI (GitHub Actions) runs the same tests on every push and pull request.

## Working rules

Short version: no direct pushes to `main`, every change is a pull request reviewed by the next person.
Full rules and the GitHub branch-protection setup: [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md).

## Shared contract

Pipeline functions, API endpoints and verdicts: [docs/contract.md](docs/contract.md).
Sample report: [docs/sample_report.json](docs/sample_report.json).

