---
id: T010
title: Open the Mac and see what was caught up, and what it cost
phase: 2
track: full
depends: T009
status: verifying
branch: task/T010-runs-by-itself
pr: 15
done:
waits:
spend: none
---
# T010: The floor runs by itself

## Brief

Approved with the plan of phase 2 on 30 December 2026. Compare it with the code again when the task starts. Rules for every task of the phase: `docs/plan/phase-2.md`.

### Goal
The owner can close the Mac overnight, open it, and see on Floor activity what was caught up, what each step did and what it cost.

### In scope
- Once a day: reports, prices and news are read for every company (free).
- A company file is written again only when a new annual or quarterly report is there. Nothing new, no AI cost.
- A time that passed while the Mac slept or the app was off is made up once, not once per missed day.
- Floor activity shows runs, their steps, result, time and cost, and the next run.
- A switch, "Automatic runs", that turns them off.

### Out of scope
Notifications, a morning note, a choice of hours on the screen, traces to outside tools (stays in `LATER.md`).

### Acceptance criteria
1. After three missed days there is one catch-up run.
2. Two runs never go at once, also with the owner pressing a button in the middle.
3. The app stopped in the middle of a run continues it after the start, without paying a finished step again.
4. No new report: the ledger shows no call.
5. One company failing never stops the others, and is tried again the next day, at most three times for one report.
6. When the month's money is used up, free reading goes on, writing waits, and the screen says until when.
7. The switch stays off after a restart.
8. The first run on the owner's Mac does not write every file at once without the owner having pressed "Write the files", which shows the highest cost first.

### Risks and what to read first
Docker Desktop has to be running, or nothing runs. The Mac's clock jumps when it wakes. Read ADR-005 and `refresh.py`.

## Build log
`apps/api/floor/daily/`: `plan.py` says when a run is due and which file is wanted, `work.py` does the steps in one thread of the API, `page.py` and `routes.py` serve the screen. Migration 0010 only adds three tables. Why it is built so: ADR-007.

Choices:
- Due at 04:00 UTC, a setting (`FLOOR_DAILY_HOUR_UTC`). By then the SEC has closed for the day, all year.
- "New report" compares reports, not their stored texts. So a new edition of the reading rules, or new questions, costs nothing by itself. A new report in which no main part was found is not paid for either.
- A company's first file is never written by the daily run, unless the owner asked for it before and it failed.
- "Write the files" sends the cost that stood beside it. Is it higher by now, nothing begins.
- One file at a time, also with the button of a company: pressed while another is written, the page says so. Before, two companies could be written at once. This is how criterion 2 is read.
- What is not the company's fault (the month's limit, no key, no credit, Anthropic not reached) puts all files off, and counts as no try. The limit of three tries is for files; free reading is tried each day.
- What does not answer is asked in two more rounds, two minutes apart, because a computer that just woke may not be connected yet.
- A run that was interrupted on an earlier day gives way to the new one. A file it had begun goes on after its last paid step.
- The switch ends a daily run after the step it is at. Files that the owner asked for go on.
- AI calls are grouped by run on the screen, as `LATER.md` asked.

Outside the brief: the containers come back with Docker (`restart: unless-stopped`), or nothing would run after the Mac was shut down until someone ran `make start`. `land_check.py` counts the new folder as Guarded.

All eight findings of the review are fixed, each with a test where it is code. For finding 7 a clock that is set back can make one more free run.

Not done: nothing ran on the owner's Mac, with real sources or with paid calls.

## Review
| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|
| 1 | major | apps/api/floor/daily/work.py:225 to 241 (`file`) | A file can be paid for twice. Whether it is needed is looked at in `without_writing`, before the lock is taken in `runs.start`, and not again under the lock. When the owner's own run of that company ends in between, `begin` finds a finished run and starts a new one for the same reports. The window is short, but it opens at each check of a waiting run, and nothing catches it (criteria 2 and 3). | In `World`, let `asker()` first do `POST /companies/AAPL/file` once, then give the asker, after `new_report()` and `wake(days=1)`: 27 paid calls instead of 18, and Apple has 3 versions instead of 2. | fixed |
| 2 | major | apps/api/floor/daily/work.py:223 to 249 (`file`) | The switch does not stop paid work that has not begun. While a daily run waits for the owner's file (up to 30 minutes), only `without_writing` is asked again, and it does not look at the switch. So the owner turns automatic runs off, reads "Nothing runs by itself.", and afterwards a file is still written and paid for. | Hold `runs.LOCK, runs.ANY`, `new_report()`, and let `while_waiting` turn the switch off and free the lock: 9 paid calls after the switch was off, Apple "written", run `switched_off`. | fixed |
| 3 | major | apps/api/floor/daily/plan.py:71 and 146, work.py:264 (`tries`); apps/web/components/floor.tsx:128 | A file that fails is tried twice within minutes, and the cost can be twice the "at most" the owner agreed to. The press during a daily run also lets that daily run write the first files (`was_asked_for`). When they fail there, the files run tries the same ones again at once. The same happens when a files run fails just before a daily run is due. Criterion 5 says the next day, and the screen says "on the next days". | No files yet, the writer gives nothing usable, press "Write the files" (offer 1.00) in the middle of a daily run: both runs show AAPL and KO as failed on the same day, 4 file runs of up to 0.50 each, so up to 2.00. Two of the three tries are gone, and after one more day it gives up. | fixed |
| 4 | minor | apps/api/floor/daily/plan.py:67 | `missed` becomes -1 when `FLOOR_DAILY_HOUR_UTC` is changed, which `.env.example` offers. The screen then says "The -1 days before had no run. This one makes up for all of them." | Run at hour 4, set the hour to 9, run again at 09:30: `missed` is -1. An earlier hour gives the same on the next day. | fixed |
| 5 | minor | apps/api/floor/daily/work.py:300 (`end_early`), apps/web/lib/floor.ts (`took`) | A file step that the app's stop cut off, and that a later run took over, gets the time of the takeover as its end. So the screen counts the days that the app was off as time worked, in the step and in the run's sum. | The case of `test_a_run_from_an_earlier_day_makes_room_and_its_file_goes_on`: Apple's step says "not done" and 48 h, for three calls. | fixed |
| 6 | minor | apps/api/floor/daily/page.py:269 to 274, apps/web/lib/floor.ts:48 | Two sentences about files that wait are not true. With the switch off, "Writing waits until 1 January" stands there, but nothing will write them then. And a run that put all its files off is summed up as "Nothing new." | Month used up, `new_report()`, two daily runs, switch off: `waits.until` is 2027-01-01T00:00Z while `next_at` is empty, and the last run has no new report, none written and none failed, so `broughtBy` gives "Nothing new." | fixed |
| 7 | minor | apps/api/floor/daily/plan.py (`is_due`), page.py (`floor_page_of`) | After a clock that was once ahead, no daily run comes until the real date catches up, and the screen goes on promising one for the next day. | Run with the clock 30 days ahead, set it back, wake on three days: still 1 run, while `next_at` is always the next morning and `due_now` is false. | fixed |
| 8 | minor | docs/architecture/overview.md, "Parts of the API" | The new part `daily`, what it may use, and that the app now works and spends by itself are not in the document. Not in `CLAUDE.md` or ADR-005 either. | `git grep -n daily -- docs CLAUDE.md` finds only the plan of phase 3. | fixed |

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.

## Outcome
Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
