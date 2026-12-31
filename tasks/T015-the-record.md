---
id: T015
title: See how each idea did since it was logged, and say if it was useful
phase: 3
track: full
depends: T014
status: todo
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
Written by `builder`, 30 lines at most: what was built, choices, differences from the brief, commands and results, what is not done.

## Review
Written by `reviewer`. Replace this text: either the line `No findings.` and what was checked, or the table alone, one row per finding. With `No findings.`, do not use the words blocker, major or minor. Status starts as `open`. The builder writes `fixed`, or `fixed in` and the commit.

| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.

## Outcome
Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
