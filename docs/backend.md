# Backend (cycle 2)

Django 5.2 + Django REST Framework API in [`backend/`](../backend). It accepts a PDF, runs the
four pipeline steps from [`contract.md`](contract.md) as a background job, stores every result in
PostgreSQL and serves the report and a CSV export. Until cycles 4 and 5 replace them, the
pipeline steps are **stubs that play back [`sample_report.json`](sample_report.json)**.

- [Run it](#run-it)
- [Endpoints](#endpoints)
- [Architecture](#architecture)
- [Replacing the stubs (cycles 4 and 5)](#replacing-the-stubs-cycles-4-and-5)
- [Verdict policy](#verdict-policy)
- [Background jobs](#background-jobs)
- [Configuration](#configuration)
- [Tests](#tests)
- [Proposed contract changes](#proposed-contract-changes)

## Run it

### With Docker (everything)

```bash
cp .env.example .env              # fill in POSTGRES_PASSWORD and DJANGO_SECRET_KEY
docker compose up -d --build db backend worker
docker compose ps                 # backend should be "healthy"
scripts/smoke_test.sh             # upload -> status -> report -> CSV; exit code 0 = OK
```

- API: <http://localhost:8000/api/> · Swagger UI: <http://localhost:8000/api/docs/> ·
  OpenAPI schema: <http://localhost:8000/api/schema/>
- Admin (read-only lists of checks, references, citations, events):
  `docker compose exec backend python manage.py createsuperuser`, then <http://localhost:8000/admin/>
- `backend` runs migrations, then gunicorn on port 8000. `worker` runs `manage.py run_worker`.
  They share the `uploads` volume. GROBID is not needed while the stubs are in use.
- To watch the progress bar move, set `STUB_STEP_DELAY=0.5` in `.env` and run
  `docker compose up -d backend worker` again.

### Locally (Django on your machine, PostgreSQL in Docker)

```bash
docker compose up -d db
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt -r requirements-dev.txt
cd backend
python manage.py migrate && python manage.py createcachetable
python manage.py runserver            # terminal 1
python manage.py run_worker           # terminal 2 (or set CHECK_RUN_MODE=sync and skip it)
```

Keep `POSTGRES_HOST=localhost` in `.env` for this. Docker Compose sets it to `db` for the
containers.

## Endpoints

Errors always look like `{"error": {"code": "...", "message": "..."}}`.

| Method and path | Success | Errors |
| --- | --- | --- |
| `POST /api/checks` | 202 | 400 `invalid_pdf` / `invalid_request`, 413 `file_too_large`, 415, 429 `throttled` |
| `GET /api/checks/{id}` | 200 | 404 `check_not_found` |
| `GET /api/checks/{id}/report` | 200 | 404, 409 `report_not_ready` |
| `GET /api/checks/{id}/export.csv` | 200 `text/csv` | 404, 409 `report_not_ready` |
| `GET /api/health` | 200 | 503 `database_unavailable` |

### `POST /api/checks`

Multipart, field `file`. Only real PDFs are accepted: the name must end in `.pdf`, the content
type must be `application/pdf`, and the file must start with `%PDF-`. The size limit is
`MAX_UPLOAD_MB`. The file is stored under a random name and deleted when the check ends.
Uploads are limited to `UPLOAD_RATE_LIMIT` per client IP.

```bash
curl -F "file=@paper.pdf;type=application/pdf" http://localhost:8000/api/checks
```

```json
{
  "check_id": "e1cd8729-bcc3-400e-9e0e-9abdfb89fc82",
  "status": "queued",
  "status_url": "http://localhost:8000/api/checks/e1cd8729-bcc3-400e-9e0e-9abdfb89fc82",
  "report_url": "http://localhost:8000/api/checks/e1cd8729-bcc3-400e-9e0e-9abdfb89fc82/report"
}
```

```bash
curl -F "file=@notes.txt" http://localhost:8000/api/checks
# 400 {"error": {"code": "invalid_pdf", "message": "Only PDF files are accepted (the file name must end in .pdf)."}}
```

### `GET /api/checks/{id}`

```bash
curl http://localhost:8000/api/checks/e1cd8729-bcc3-400e-9e0e-9abdfb89fc82
```

```json
{
  "check_id": "e1cd8729-bcc3-400e-9e0e-9abdfb89fc82",
  "status": "running",
  "percentage": 67,
  "current_step": "validate",
  "latest_lookups": [
    "Extracted 3 references from the PDF",
    "Linked 3 citations to references",
    "OpenAlex: Attention Is All You Need (found)",
    "Crossref: Scaling effects in tiny models (found)"
  ],
  "error": null
}
```

- `status`: `queued` → `running` → `done` or `failed`.
- `current_step`: `extract`, `link`, `validate` or `check`. It is `null` while queued. After the
  check ends it keeps the last step that ran, so a failed check shows where it failed.
- `latest_lookups`: the last 5 events, oldest first (new lines appear at the bottom).
- `error`: a short message for the user, only when `status` is `failed`, e.g.
  `"Something went wrong while checking this PDF. Please try again later."`.
  It never contains a stack trace; the traceback goes to the logs.

### `GET /api/checks/{id}/report`

```bash
curl http://localhost:8000/api/checks/e1cd8729-bcc3-400e-9e0e-9abdfb89fc82/report
```

The response validates against [`report.schema.json`](report.schema.json). With the stub
pipeline it is exactly [`sample_report.json`](sample_report.json) apart from `check_id`.
References are in the order of the paper's reference list, and `summary` is counted from
them. Before the check is `done`:

```json
{"error": {"code": "report_not_ready", "message": "The report is not ready yet (status: running). Poll GET /api/checks/{id} until status is 'done'."}}
```

### `GET /api/checks/{id}/export.csv`

```bash
curl -OJ http://localhost:8000/api/checks/e1cd8729-bcc3-400e-9e0e-9abdfb89fc82/export.csv
# saves citetrace-e1cd8729-....csv
```

```csv
id,title,authors,year,doi,verdict,reason,exists,source_database,match_score,citations
ref-1,Attention Is All You Need,A. Vaswani; N. Shazeer,2017,,green,Record found in OpenAlex and the abstract supports the claim.,yes,openalex,0.97,"[1] (Introduction, p. 1)"
```

The file is UTF-8 with a BOM, so Excel shows Macedonian and accented text correctly. Fields are
quoted by Python's `csv` module. Text cells that start with `=`, `+`, `-`, `@`, a tab or a CR
get a leading `'`, so spreadsheets don't run them as formulas.

### `GET /api/health`

`{"status": "ok"}` when the database answers, 503 otherwise. Docker uses it as the
healthcheck.

## Architecture

```mermaid
flowchart LR
    client([Frontend / curl]) -->|HTTP| api

    subgraph backend["backend/ (Django)"]
        api["checks/api<br/>views, serializers,<br/>error handler"] --> svc["services/checks.py<br/>create_check, get_status,<br/>build_report, export_csv"]
        svc -->|sync mode| runner
        svc --> report["services/report.py<br/>DB → report dict"]
        worker["run_worker<br/>(jobs/worker.py)"] -->|claim_next_job<br/>SKIP LOCKED| queue["jobs/queue.py"]
        worker --> runner["services/runner.py<br/>PipelineRunner"]
        runner --> verdicts["services/verdicts.py<br/>pure policy"]
        runner --> registry["pipeline/registry.py<br/>PIPELINE_BACKEND"]
        registry --> stub["pipeline/stub.py<br/>StubPipeline"]
        registry --> adapter["pipeline/contract_adapter.py<br/>ContractPipeline"]
    end

    adapter --> contract["pipeline/contract.py<br/>extract · link · validate · check"]
    stub -.reads.-> sample[(docs/sample_report.json)]
    svc --> db[(PostgreSQL)]
    queue --> db
    runner --> db
    report --> db
```

| Layer | Responsibility |
| --- | --- |
| `checks/api/` | HTTP only: validate input, call one service, shape the response. |
| `checks/services/checks.py` | Use cases. Raises service errors that `api/exceptions.py` maps to HTTP codes. |
| `checks/services/runner.py` | Runs one check: steps, progress, events, error handling, file cleanup. |
| `checks/services/report.py` | The only code that turns DB rows into the report shape. |
| `checks/services/verdicts.py` | Pure functions: the verdict policy. No Django. |
| `checks/pipeline/` | The `Pipeline` protocol and its two implementations. |
| `checks/jobs/` | DB-backed queue and the worker loop. |
| `checks/models.py` | `Check`, `Reference`, `Citation`, `CheckEvent`. Data only. |

The foreign key to `Check` is called `check_run`. A field called `check` would hide Django's
`Model.check()`.

### How a check runs

1. `POST /api/checks` validates the PDF, stores it as `uploads/<uuid>.pdf`, and saves a
   `Check` with status `queued`.
2. A worker claims it (`running`). In `sync` mode the request runs it straight away instead.
3. `PipelineRunner` calls the pipeline:

   | Step | Calls | Stores | Progress |
   | --- | --- | --- | --- |
   | extract | `extract(pdf_path)` once | paper fields, `Reference` rows | 0 → 20 |
   | link | `link(paper)` once | `Citation` rows | 20 → 40 |
   | validate | `validate(reference)` per reference | `exists`, `matched_record`, `source_database`, `match_score` | 40 → 80, per reference |
   | check | `check(citation, evidence)` per citation | citation verdict and reason, `closest_passage`, then the reference verdict | 80 → 100, per reference |

   Each lookup also writes a `CheckEvent` ("Crossref: ... (found)").
4. The check ends as `done` (100%) or `failed` with a user-facing `error`. Either way the PDF is
   deleted in a `finally` block.
5. The report and CSV are built from the DB, never from the JSON file.

## Replacing the stubs (cycles 4 and 5)

The runner only knows the `Pipeline` protocol (`checks/pipeline/base.py`) and the dataclasses in
`pipeline/contract.py`. **No backend code changes are needed.**

1. Implement `extract`, `link`, `validate` (cycle 4) and `check` (cycle 5) in
   `pipeline/contract.py`, or in modules it calls. Keep the signatures and return types.
2. For problems the user can fix, raise `PipelineError` with a plain message. The message appears
   as-is in the status `error` field:

   ```python
   from checks.pipeline.errors import PipelineError

   raise PipelineError("This PDF looks scanned: no text could be extracted.")
   raise PipelineError("No reference list was found in this PDF.")
   ```

   Any other exception fails the check with a generic message and logs the full traceback.
   Until a function is implemented, its `NotImplementedError` becomes
   "The 'extract' step is not implemented yet."
3. Give the evidence for `check()` as `matched_record["abstract"]` in the `ValidationResult`. If
   it's missing or empty, the backend doesn't call `check()`, and the citation is
   yellow "could not be checked".
4. Set `PIPELINE_BACKEND=contract` in `.env` and restart: `docker compose up -d backend worker`.
5. Run `scripts/smoke_test.sh path/to/real-paper.pdf`. The report must still validate against
   the schema (the backend tests check this for the stub; add a test with your pipeline too).
6. You can switch back to `PIPELINE_BACKEND=stub` at any time, e.g. for frontend work.

A pipeline step can take minutes, so run real checks in `worker` mode, not `sync`.

## Verdict policy

Implemented in `checks/services/verdicts.py` and tested case by case in
`backend/tests/test_verdicts.py`.

| Situation | Reference verdict | Reason |
| --- | --- | --- |
| `validate` says not found | red | "No matching record in Crossref, OpenAlex or Semantic Scholar." |
| Found, every citation check is green | green | The citation's reason (one citation), or "Record found in X and all N citations are supported by the source." |
| Found, but a citation is yellow (or red, see below) | yellow | The citation's reason; with several citations it is prefixed with the citation that caused it: "[2] (Related work, p. 2): ..." plus "N other citations also need review." |
| Found, but there is no abstract to check against | yellow | "Record found in X, but it has no abstract to check the claim against (could not be checked)." |
| Found, but never cited in the text | green | "Record found in X; the paper does not cite it in the text." |

A `check()` result of red is shown as yellow at reference level. In the contract, red means
"not found", and this record was found.

## Background jobs

There's no Redis or Celery: **the `checks` table is the queue.**

- `claim_next_job()` runs `SELECT ... FOR UPDATE SKIP LOCKED` on the oldest `queued` check inside a
  transaction and marks it `running`. Two workers never get the same check, so you can run
  several: `docker compose up -d --scale worker=3`.
- `run_worker` polls every `WORKER_POLL_SECONDS` when idle. On SIGTERM or SIGINT it finishes the
  current check, then exits. Compose gives it `stop_grace_period: 2m`.
- On start-up the worker marks checks that have been `running` for more than
  `STALE_CHECK_MINUTES` as `failed` (their worker died) and deletes their files.
- `python manage.py cleanup_uploads [--minutes 60] [--dry-run]` deletes stored PDFs that no
  queued or running check uses and that are older than `ORPHAN_UPLOAD_MINUTES`. Run it from cron,
  e.g. `docker compose exec backend python manage.py cleanup_uploads`.
- `CHECK_RUN_MODE=sync` runs the check inside the upload request. It's used by the tests and is
  handy for quick demos without a worker.

## Configuration

All settings come from environment variables. The root `.env` is read too; see `.env.example`
for every variable with a comment. Backend-specific ones:

| Variable | Default | Meaning |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | — | Required when `DJANGO_DEBUG=false`. |
| `DJANGO_DEBUG` | `false` | Turn it on for local development only. |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated. |
| `DATABASE_URL` | — | If set, wins over the `POSTGRES_*` variables. |
| `POSTGRES_HOST` | `localhost` | Compose sets `db`. |
| `PIPELINE_BACKEND` | `stub` | `stub` or `contract`. |
| `CHECK_RUN_MODE` | `worker` | `worker` or `sync`. |
| `STUB_STEP_DELAY` | `0` | Seconds the stub waits per call (so you can see progress). |
| `MAX_UPLOAD_MB` | `20` | Upload size limit (413 above it). |
| `UPLOAD_RATE_LIMIT` | `10/minute` | Uploads per IP; empty turns it off. |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173` | The Vite dev server. |
| `MEDIA_ROOT` | `backend/media` | Where uploads wait; relative paths are relative to the repo root. |
| `LOG_LEVEL` | `INFO` | Logs go to stdout in logfmt; runner lines carry `check_id`. |
| `WORKER_POLL_SECONDS`, `STALE_CHECK_MINUTES`, `ORPHAN_UPLOAD_MINUTES` | `1`, `30`, `60` | Worker tuning. |

## Tests

```bash
docker compose up -d db        # the backend tests need PostgreSQL
pytest                         # repo tests (root tests/)
cd backend && pytest           # backend tests (backend/tests/), settings: config.settings_test
ruff check . && ruff format --check .
```

The backend tests cover uploads (valid, not a PDF, too big, missing, throttled), the full flow in
sync mode, with the report checked against the schema and compared to the sample, 404 and 409
responses, the CSV, failures and file cleanup, the verdict table, the queue (including a real
`SKIP LOCKED` test with two connections), the worker, the registry and the admin. The test PDF is
generated in code. CI runs everything against a `postgres:16` service, plus ruff, a migration
check and the Docker build.

## Proposed contract changes

These are gaps found while building the backend. None of them is applied:
`docs/contract.md`, `pipeline/contract.py` and `docs/report.schema.json` are unchanged.
Each needs the team's approval.

1. **`ValidationResult` has no `reason`.** The red reason is a fixed sentence in the backend
   right now. Proposal: add `reason: str | None`, e.g. "Closest Crossref match has a different
   year (2019 vs 2021)".
2. **The evidence for `check()` isn't specified.** The backend uses
   `matched_record["abstract"]`. Proposal: document it in `contract.md`, or add
   `abstract: str | None` to `ValidationResult`.
3. **The status response has no `error` field.** The backend adds `error` (null unless `failed`).
   Proposal: add it to the `GET /api/checks/{id}` example in `contract.md`.
4. **The report schema has no verdict per citation.** The backend stores a verdict and reason per
   citation, but the report only shows them per reference. Proposal: add optional
   `verdict` and `reason` to the citation items in `report.schema.json`, so the results page can
   show which sentence is the problem.
5. **Smaller ones:** the reference `venue` is extracted but missing from the report schema.
   `contract.md` doesn't say what `current_step` is while queued (the backend sends `null`).
   `pipeline/contract.py` isn't ruff-formatted, so it is excluded from linting until the team
   agrees to reformat it.
