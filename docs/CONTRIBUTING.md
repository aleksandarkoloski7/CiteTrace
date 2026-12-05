# Working rules

- One cycle is active at a time. The next person starts when the previous "Done when" is true.
- One repository. **Nobody pushes directly to `main`.** Every change is a pull request.
- Every pull request is reviewed by the **next person** in the cycle order.
- Keys and passwords are never committed. Use `.env` (ignored by git); document new variables in `.env.example`.
- Changes to `docs/contract.md`, `pipeline/contract.py` or `docs/report.schema.json` need approval from the whole team.
- Backend and frontend run on sample data until the real pipeline functions replace the stubs.

## Branches and commits

- Branch names: `cycle-2/upload-endpoint`, `cycle-3/results-table`, ...
- Small PRs, one idea each. CI must be green before merging.

## Review

Merge only after CI is green and the next person has approved the pull request.