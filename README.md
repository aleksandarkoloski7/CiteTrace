# CiteTrace 

Detecting unreliable references and unsupported claims in academic papers.
Upload a PDF; every citation gets a verdict: **green** (verified), **yellow** (needs review) or **red** (not found).

> Student team project. Results are indicators, not accusations.

## Repository layout

```
backend/    Django + DRF API (cycle 2)
frontend/   React + Vite + TypeScript + Tailwind (cycle 3)
pipeline/   extract, link, validate, check (cycles 4-5); contract.py defines the shapes
docs/       shared contract, report schema, sample report, working rules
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

## Tests

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

CI (GitHub Actions) runs the same tests on every push and pull request.

## Working rules

Short version: no direct pushes to `main`, every change is a pull request reviewed by the next person.
Full rules and the GitHub branch-protection setup: [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md).

## Shared contract

Pipeline functions, API endpoints and verdicts: [docs/contract.md](docs/contract.md).
Sample report: [docs/sample_report.json](docs/sample_report.json).

