---
id: T015
title: See how each idea did since it was logged, and say if it was useful
phase: 3
track: full
depends: T014
status: review
branch: task/T015-the-record
pr:
done:
waits:
spend:
---
# T015: The record and your feedback

## Brief

Approved with the plan of phase 3 on 31 December 2026. Compare it with the code again when the task starts. Rules, marks and costs for every task of the phase: `docs/plan/phase-3.md`.

### Goal
The owner can see how each idea did since it was logged, also the rejected ones, and say whether it was useful.

### In scope
- Ideas screen: open, ended and rejected ideas, newest first.
- Since logging: the change of the price, and of the S&P 500 or TA-125 in the same days, both by code. It says that dividends are not counted.
- An idea ends when its "wrong if" is met, or its time is up. Code checks it in the daily run and writes an event with the figure or price that decided. The owner can also end one, with a reason.
- Tests that code cannot check show "you check", with a reminder at the date.
- Feedback: useful, not useful, already knew it. With it, one reason from a short list, and a free note.
- The reasons from the list, counted, go to the scout of T016. The free note stays on this computer and never goes to a model.
- A summary in numbers: logged, open, ended how, against the index. Under 20 ended ideas it says "too early to judge".

### Out of scope
Whether the owner bought, amounts, charts of the record, learning from results by a model.

### Acceptance criteria
1. Results worked out by hand for a rise, a fall, a split after logging, and a shekel share.
2. The logged price shown never changes after a split. The return is still right.
3. A "wrong if" met on a day when the Mac slept is found later, with the right day.
4. A missing or old price shows as such, and never ends an idea.
5. Rejected ideas have the same record, so the challenger can be judged too.
6. A changed mind about feedback adds a row and keeps the old one.
7. No test, log or question to a model holds the free note.

## Build log
Built on the branch of T014 (PR 21), in `floor/record` (new, Guarded in `land_check.py`), `calculations/record.py`, migration 0017 and a step "Ideas" in the daily run, after all reading and before the files. No AI, no cost.

Choices:

- A result needs today's reading of the logged day to fit the logged price within 0.5%, splits worked in. So a split that the source names before its prices show it gives no number, and ends nothing.
- "The same days": the index at the logged day and at the day of the share's close, or the last day before each with one. As long as the index is not read up to there, only the share's change is shown.
- Time is up only when a close of that day or later is there, so a holiday is told from a missing price. With a "wrong if" on a figure, the reports must have been read after the last day too.
- A report counts when it was filed in time and is about a later period than the newest one at the logging.
- The result of an ended idea is stored once, because Yahoo's prices go back six years only.
- The page works an end out by itself. Before the daily run stored it, it says so.
- "You check": a reminder on the day of the event, and 14 days before the time is up. It stays until answered, also after the time was up. "One happened" ends the idea.
- An owner's end takes the close of that day, so its result comes a day later.
- The note and the reason for ending are cleaned, limited to 1,000 characters, and in no log: the engine hides the values in its errors now (`hide_parameters`).
- The short list of reasons is mine: 3 for good, 4 for bad.

Changed outside the package: `GET /ideas` became `GET /record`, which holds the same rows with their record. `api.ts` can send a body, in the same words as in PR 20.

For whoever merges later: PR 22 also replaces the two rules about steps and sorts the steps into stages. The later migration must allow both `note` and `record`, and its `down_revision` must name the one before it.

Not done: real prices and reports. The reasons are only counted; T016 is their first user.

## Review
Written by `reviewer`. Replace this text: either the line `No findings.` and what was checked, or the table alone, one row per finding. With `No findings.`, do not use the words blocker, major or minor. Status starts as `open`. The builder writes `fixed`, or `fixed in` and the commit.

| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.

## Outcome
Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
