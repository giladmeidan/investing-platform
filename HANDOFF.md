# Handoff

One page, 60 lines at most. Rewritten, never appended to. Finished work is in git and the task files, not here.

## Where we are

The gate (T001), the app shell (T002), company figures (T003), prices (T004) and news (T005) are built. That is all of phase 1. A company on the Companies screen opens to five years of sales, profits and cash flow from the SEC, each linked to its report. It also shows the last price, its changes and a chart, in dollars or shekels, from Yahoo, and recent headlines from Yahoo's news feed. The Refresh button or `make refresh` reads all three. The owner approved the plan of phase 1 on 30 December 2026, and has not yet run its demo.

## What a new session would get wrong

- The company list in the repository is only an example. The owner's real list is `config/companies.local.yaml` on their Mac. It never goes into git, a task file, a screenshot or a pull request.
- On a cloud machine, Docker builds need one command first: "Machine" in `docs/process/gotchas.md`.
- The browser never talks to the API. The web app does, in `apps/web/lib/api.ts`.
- After a change to the API's answers, run `make api-types`.
- Which SEC value becomes a year's figure is decided in `apps/api/floor/sources/sec_answers.py`. Read "Data sources" in `docs/process/gotchas.md` before touching it.
- What Yahoo's answer means is decided in `apps/api/floor/sources/yahoo_answers.py`. Only the prices of a series' last good reading are shown; older rows stay stored.
- The database tests and the browser journey read `apps/api/tests/samples` and invented prices, never the SEC or Yahoo.
- The news feed is read by ticker, never by name, and Yahoo itself files some stories under a company with a similar name (`docs/process/gotchas.md`).
- Phase 1 has no AI in it, so it needs no key.

## Next

The security pass over phase 1, the owner's demo (`docs/demo-phase-1.md`) and the retro. Then phase 2 is planned.

## Waiting on the owner

To run the demo and say if phase 1 is done.
