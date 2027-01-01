# Handoff

One page, 60 lines at most. Rewritten, never appended to. Finished work is in git and the task files, not here.

## Where we are

Phase 1 is finished: the owner ran its demo on 30 December 2026 and accepted it. A company on the Companies screen opens to five years of figures from the SEC, each linked to its report, its share price in dollars or shekels, and recent headlines. The Refresh button or `make refresh` reads all three. What we learned is in `docs/plan/retro-phase-1.md`.

The owner approved phase 2, the first agents, on 30 December 2026: T006 to T010, one after the other. T006, the spending limit, is built and has made its one real call. T007 reads the text of the latest annual and quarterly report: the business, the risks and management's view, in numbered passages that open in the original. T008 writes a company file from it: press "Write the file" on a company. T009 adds the fact checker: a second model reads each sentence beside its passages, and what does not stand is corrected once or taken out. A file takes 2 to 3 minutes and 6 to 9 cents. Every number in the real files was right, but some sentences still leave out what matters: the list is under AC6 in `tasks/T009-fact-checker.md`. T010 runs all of it once a day, makes up for missed days once, and shows each run on Floor activity; first files wait for "Write the files" there. The owner accepted the phase on 31 December 2026. Still to see on their Mac: their companies' files, a daily run after a real sleep, and one with a new report (`docs/plan/retro-phase-2.md`).

T011 fills two gaps in the figures: the cash flow of second and third quarters, and the operating profit of a company that names none. Such a figure is marked "calculated" on the company's page and opens to the two it comes from.

T012 began phase 3: a company's page lists what it announced to the SEC since its last report (forms 8-K and 6-K), and opens the text. No AI reads it yet.

T013: a company's page says how many years of profit its price is, today and at the end of each of the last five years. No AI. The S&P 500 and the TA-125 are read with the prices, for T015 and Today. An app from before T013 needs one refresh.

T017: Today shows a daily note, made by the daily run after each trading day: both indexes, the dollar, the largest moves, new reports and announcements, and on top at most 6 sentences by an AI editor when something new was filed. In nine real filings no wrong number stood, but code still takes out true sentences. The Saturday meeting and the ideas in the note are T022, after T016.

T018 was brought forward, beside T014: on Ask the owner puts a question about their companies and gets sentences with sources, or is told what the floor cannot see. It does not know ideas yet (`tasks/LATER.md`).

## What a new session would get wrong

- **A model is asked only through `asker` in `apps/api/floor/llm/ask.py`,** which reserves the highest cost first (ADR-006). A test fails for any other way.
- The key is only in `.env` on the owner's Mac, as `FLOOR_ANTHROPIC_API_KEY`, and paid runs happen only there, with the owner's allow. Rules and costs: `docs/plan/phase-2.md`.
- Most code of the API is now Guarded: someone who did not build it merges it (`docs/process/standing-answers.md`).
- The company list in the repository is only an example. The owner's real list is `config/companies.local.yaml` on their Mac. It never goes into git, a task file, a screenshot or a pull request.
- On a cloud machine, Docker builds need one command first: "Machine" in `docs/process/gotchas.md`.
- The browser never talks to the API. The web app does, in `apps/web/lib/api.ts`.
- **The app spends money by itself now:** a new report has its file written again, and the daily note has its text written when something was filed. When and how often: ADR-007.
- After a change to the API's answers, run `make api-types`.
- Which SEC value becomes a year's figure is decided in `apps/api/floor/sources/sec_answers.py`. Read "Data sources" in `docs/process/gotchas.md` before touching it.
- Where a part of a report begins and ends is decided in `apps/api/floor/sources/report_parts.py`. When it is not clear, the part is "not found"; nothing is guessed. A company file says which part it did without.
- **The questions to the models are tied to `apps/api/evals/baseline.json`.** Change one, or the check of the answers, and the gate fails until `make eval-baseline` ran on the Mac ("Evaluation" in `docs/process/testing.md`).
- **A split counts only when the reports prove it** (`calculations/valuation.py`), because Yahoo's list also holds spin-offs. Never divide by a split without asking `unsure_days`.
- Ask has questions, cases and a baseline of its own (`agents/ask`, `make eval-ask`). Its fact checker is the company file's, so changing that one breaks both baselines.
- What Yahoo's answer means is decided in `apps/api/floor/sources/yahoo_answers.py`. Only the prices of a series' last good reading are shown; older rows stay stored.
- The database tests and the browser journey read `apps/api/tests/samples` and invented prices, never the SEC or Yahoo.
- The news feed is read by ticker, never by name, and Yahoo itself files some stories under a company with a similar name. Its terms are about showing headlines: see "Revisit when" in ADR-004 before an agent reads them.
- A new figure or source is tried on real companies by someone who did not build it (`docs/process/testing.md`).

## Next

Phase 3, ideas with a challenger, approved on 31 December 2026: T012 to T018, one after the other. T012, T013 and T018 (all but its ideas part) are merged; T014 is being built. The owner's app is at 5cb9dd9, the end of phase 2; each update needs their yes. Rules, marks and costs: `docs/plan/phase-3.md`. The results of the trial week (6 January 2027) and what the owner liked or missed on its three idea cards go into the brief of T014.

## Waiting on the owner

Push protection on GitHub (Settings, Code security) is off. It would stop a key from being pushed to this public repository.
