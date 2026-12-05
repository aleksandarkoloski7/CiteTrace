# Shared contract

Written in cycle 1. **Changing it needs the whole team's agreement** (open a PR, everyone approves).

Code shapes live in [`pipeline/contract.py`](../pipeline/contract.py).
The report format is defined by [`report.schema.json`](report.schema.json), with an example in [`sample_report.json`](sample_report.json).

## Pipeline functions

| Function | Input | Output | Cycle |
| --- | --- | --- | --- |
| `extract(pdf)` | PDF file | Paper: title, authors, venue, year, abstract, sections, references with ids | 4 |
| `link(paper)` | Paper | Citations: marker, reference id, citing sentence, section, page | 4 |
| `validate(reference)` | One reference | Exists or not found, matched record, source database, match score | 4 |
| `check(citation, evidence)` | Citation and cited text | Verdict (green, yellow, red), reason, closest passage | 5 |

## API endpoints

| Endpoint | Purpose | Used by |
| --- | --- | --- |
| `POST /api/checks` | Upload a PDF; returns a check id | Landing |
| `GET /api/checks/{id}` | Status, percentage, current step, latest lookups | Progress |
| `GET /api/checks/{id}/report` | Paper details, summary counts, references with verdicts and evidence | Results |
| `GET /api/checks/{id}/export.csv` | The reference table as a CSV file | Results |

### `GET /api/checks/{id}` response

```json
{
  "check_id": "demo-0001",
  "status": "running",
  "percentage": 40,
  "current_step": "validate",
  "latest_lookups": ["Crossref: Attention Is All You Need (found)"]
}
```

`status` is one of `queued`, `running`, `done`, `failed`.

## Verdicts

| Verdict | Meaning | What the reader does next |
| --- | --- | --- |
| Green: Verified | Exists, matches the database record, and the source supports the claim. | No action needed. |
| Yellow: Needs review | Exists, but the source may not support the claim or could not be checked. | Open the source and read the passage. |
| Red: Not found | No matching record in any database. | Check the citation for typos or an invented source. |