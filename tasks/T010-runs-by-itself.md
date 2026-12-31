---
id: T010
title: Open the Mac and see what was caught up, and what it cost
phase: 2
track: full
depends: T009
status: done
branch: task/T010-runs-by-itself
pr: 15
done: 2026-12-31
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
`apps/api/floor/daily/`: `plan.py` says when a run is due and which file is wanted, `work.py` does the steps in one thread of the API, `page.py` and `routes.py` serve the screen. Migration 0011 only adds three tables. Why it is built so: ADR-007.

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

After the verification: with too little left of the month's limit, the button "Write the files" gives way to that reason, instead of making an empty run. The browser test now looks at the row of each company. Its Coca-Cola file fails because the invented writer has nothing for one part of that sample, not in the runs.

An answer that arrived in the moment before a stop, and was not saved yet, is paid for again: one question, inside the limit of that file. That is ADR-002's way, unchanged.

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
| 9 | major | apps/api/floor/daily/plan.py (`need_of`), agents/runs.py (`last_run`, `begin`) | A clock that was ahead while a file was written makes the app pay for the same file again every day: the last file and the last run are the ones with the newest time. A file that failed would be noted as written, and a run that stopped begins anew. Only the month's limit stops it. Found by the separate reader. | Move the times of the files so far 30 days ahead, one new report, wake on six days: 18 calls each day. With a right clock: 18, then 0. | fixed |
| 10 | minor | apps/api/floor/daily/plan.py (`failed_since`) | A run asked for that fails at 03:55 UTC is tried again at 04:00, not on the next day (criterion 5). Found by the separate reader. | Files fail at 03:55, wake at 04:00: 10 calls, then 10 more. | fixed |

## Verification
Run on 31 December 2026 (the machine's clock) at 37a369c, on a throw-away copy (`scripts/test_stack.sh verify`, invented sources and model, nothing paid). "Days later" means the stored times were moved back in the database. Not tried: the owner's Mac, a real sleep, real sources, paid calls. **CI `verify` is red on 37a369c** (step `journey`, `journey.spec.ts:394`; the same on a second local copy): KO's file fails with `part_empty`, so "Files to write" stays. Line 393 passes although KO was not written. Screenshots: `screens/T010/` in the project files.

AC1: after three missed days, one catch-up run.
$ move run 1 (daily) and run 2 (files) 4 days back; POST /floor/automatic?on=true
run 3 daily done due 2026-12-31T04:00:00Z missed 3
daily | 2026-12-27 04:00:00+00 | 0
daily | 2026-12-31 04:00:00+00 | 3
(woken twice more the same day: `select count(*) from floor_runs where kind='daily'` stays 2)

AC2: never two runs at once, also with a button pressed in the middle.
$ POST /floor/files?highest=1.50 ; again ; POST /companies/KO/file ; POST /companies/AAPL/file
{"why_not":null}
{"why_not":"They are being written."}
{"started":false,"why_not":"Another company's file is being written, and one is written at a time. Load this page again in a few minutes."}
{"started":false,"why_not":"It is being written already."}
$ during a daily run: POST /floor/files?highest=1.00 ; POST /companies/TSEM/file ; poll open runs | files being written
8:daily running, 9:files waiting | 1
8:daily running, 9:files waiting | 0
9:files running | 0
8 | TSEM | done | not_needed    (written once, by the button)

AC3: stopped in the middle, it goes on without paying a saved step again.
$ docker kill the api during a daily run, then docker start
before: reader answered 13:25:26.292, :27.087, :27.790, :28.488, :29.088 ; reader open :29.392 ; checkpoints up to step 6
after:  the same five rows, then reader answered 13:25:36.531, writer, fact checker ... ; no earlier call repeated
11 | TSEM | done | written ; runs 10 and 11 ended
Limit of this: in an earlier kill (files run, during KO) the reader's answer had arrived but its step was not yet saved, and it was asked and paid a second time (two `reader answered` rows, 13:18:11 and 13:18:48). The call cut off in flight stays counted as `open | 0.0080000000`.

AC4: no new report, no call.
$ next day, everything written or given up; select count(*) from ai_calls
calls 70 -> 70
AAPL | nothing_new ; AAPL | not_needed ; TSEM | nothing_new ; TSEM | not_needed

AC5: one company's failure stops no other; next day; three tries at most.
run 2 files done written ['AAPL', 'TSEM'] failed 1
    KO file failed A part had no sentence left after the checks, so there is no new file.
run 3 (next day): KO file failed ... ; run 4 (next day): KO file failed ...
run 5 (day after): KO file done not tried again for these reports; the button on the company's page still works
total 44 -> 44

AC6: month used up: reading goes on, writing waits, the screen says until when.
$ FLOOR_AI_MONTH_USD=0.026 (spent $0.025571), two newer reports put in the database, next day
news | done | read | 4 ; prices | done | read | 4 ; dollar | done | read | 1
AAPL file put_off This month's limit leaves no room for the call, so it was not made. 0
screen: "Writing waits until 1 Jan 2027, 04:00 UTC. This month's limit leaves no room for the call, so it was not made. That was for AAPL, TSEM. Reading goes on."

AC7: the switch stays off after a restart.
$ screen: Tab to the switch, Space; next run made due; docker restart db, api, web; then the api made again with FLOOR_DAILY_ON=true
DAILY_ON=true
automatic False next_at None due_now False
select automatic from floor_switch -> f ; select count(*), max(id) from floor_runs -> 7 | 7

AC8: the first run writes nothing before "Write the files", which shows the highest cost.
$ POST /floor/automatic?on=true on an empty database; select count(*), sum(cost) from ai_calls; from company_files
0 | 0
0
screen: "Write the files  It costs $1.50 at most, $0.50 for each."
$ later, POST /floor/files?highest=0.10
{"why_not":"More files are to be written by now. Look at the new highest cost."}

Tried beyond the brief: a double click on "Write the files" made one run. With the month used up the button is still active: pressing it makes a run that ends at once with "2 files wait." at $0, and one more `stopped | month_limit` row in the ledger each time. The switch works with the keyboard. With the API stopped the screen says "The activity cannot be read". No sideways scrolling at 1280 or 390.

## Outcome
Once a day the app reads every company's reports, prices and news, and has a file written again when a new report is there. Missed days are made up by one run. Floor activity shows each run with its steps, time and cost, the next run, the switch, and "Write the files" with its highest cost.

In `LATER.md`: a button that stops files already asked for, and a choice of hour on the screen. Taken out: grouping the AI calls, which is done.

Learned: a check of what is needed before a lock has to be made again under it, and "tried again the next day" has to hold across two kinds of runs. The review found both.

Still to see: the first runs on the owner's Mac, with a real sleep.
