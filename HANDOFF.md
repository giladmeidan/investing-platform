# Handoff

One page, 60 lines at most. Rewritten, never appended to. Finished work is in git and the task files, not here.

## Where we are

The gate (T001), the app shell (T002) and company figures (T003) are built. A company on the Companies screen opens to five years of sales, profits and cash flow from the SEC, each linked to its report. The Refresh button or `make refresh` reads them. The owner approved phase 1 on 30 December 2026.

## What a new session would get wrong

- The company list in the repository is only an example. The owner's real list is `config/companies.local.yaml` on their Mac. It never goes into git, a task file, a screenshot or a pull request.
- On a cloud machine, Docker builds need one command first: "Machine" in `docs/process/gotchas.md`.
- The browser never talks to the API. The web app does, in `apps/web/lib/api.ts`.
- After a change to the API's answers, run `make api-types`.
- Which SEC value becomes a year's figure is decided in `apps/api/floor/sources/sec_answers.py`. Read "Data sources" in `docs/process/gotchas.md` before touching it.
- The database tests and the browser journey read `apps/api/tests/samples`, never the SEC.
- Phase 1 has no AI in it, so it needs no key.

## Next

1. T004, prices and charts.
2. T005, news, then the phase 1 demo.

## Waiting on the owner

- `SEC_CONTACT` in `.env` on their Mac. Until then, a refresh only explains what to add.
