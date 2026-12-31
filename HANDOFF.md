# Handoff

One page, 60 lines at most. Rewritten, never appended to. Finished work is in git and the task files, not here.

## Where we are

Phase 1 is finished: the owner ran its demo on 30 December 2026 and accepted it. A company on the Companies screen opens to five years of figures from the SEC, each linked to its report, its share price in dollars or shekels, and recent headlines. The Refresh button or `make refresh` reads all three. What we learned is in `docs/plan/retro-phase-1.md`.

The owner approved phase 2, the first agents, on 30 December 2026: T006 to T010, one after the other. T006, the spending limit, is built and has made its one real call. T007 reads the text of the latest annual and quarterly report: the business, the risks and management's view, in numbered passages that open in the original. T008 writes the first company file from it: press "Write the file" on a company. It takes about a minute and 4 to 7 cents. Two readings of three real files found every number right, but some sentences leave out what matters: the list is under AC9 in its task file.

## What a new session would get wrong

- **A model is asked only through `asker` in `apps/api/floor/llm/ask.py`,** which reserves the highest cost first (ADR-006). A test fails for any other way.
- The key is only in `.env` on the owner's Mac, as `FLOOR_ANTHROPIC_API_KEY`, and paid runs happen only there, with the owner's allow. Rules and costs: `docs/plan/phase-2.md`.
- Most code of the API is now Guarded: someone who did not build it merges it (`docs/process/standing-answers.md`).
- The company list in the repository is only an example. The owner's real list is `config/companies.local.yaml` on their Mac. It never goes into git, a task file, a screenshot or a pull request.
- On a cloud machine, Docker builds need one command first: "Machine" in `docs/process/gotchas.md`.
- The browser never talks to the API. The web app does, in `apps/web/lib/api.ts`.
- After a change to the API's answers, run `make api-types`.
- Which SEC value becomes a year's figure is decided in `apps/api/floor/sources/sec_answers.py`. Read "Data sources" in `docs/process/gotchas.md` before touching it.
- Where a part of a report begins and ends is decided in `apps/api/floor/sources/report_parts.py`. When it is not clear, the part is "not found"; nothing is guessed. A company file says which part it did without.
- **The questions to the models are tied to `apps/api/evals/baseline.json`.** Change one, or the check of the answers, and the gate fails until `make eval-baseline` ran on the Mac ("Evaluation" in `docs/process/testing.md`).
- What Yahoo's answer means is decided in `apps/api/floor/sources/yahoo_answers.py`. Only the prices of a series' last good reading are shown; older rows stay stored.
- The database tests and the browser journey read `apps/api/tests/samples` and invented prices, never the SEC or Yahoo.
- The news feed is read by ticker, never by name, and Yahoo itself files some stories under a company with a similar name. Its terms are about showing headlines: see "Revisit when" in ADR-004 before an agent reads them.
- A new figure or source is tried on real companies by someone who did not build it (`docs/process/testing.md`).

## Next

T009, the fact checker. What it has to catch, because code cannot, is in `tasks/LATER.md`.

## Waiting on the owner

Nothing.
