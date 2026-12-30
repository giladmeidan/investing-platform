---
id: T010
title: Open the Mac and see what was caught up, and what it cost
phase: 2
track: full
depends: T009
status: todo
branch: task/T010-runs-by-itself
pr:
done:
waits:
spend:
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
- A switch, "Automatic runs", that turns them off. Protection against being framed by another site (`LATER.md`), because this is the first button that changes something.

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
Written by `builder`, 30 lines at most: what was built, choices, differences from the brief, commands and results, what is not done.

## Review
Written by `reviewer`. Replace this text: either the line `No findings.` and what was checked, or the table alone, one row per finding. With `No findings.`, do not use the words blocker, major or minor. Status starts as `open`. The builder writes `fixed`, or `fixed in` and the commit.

| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.

## Outcome
Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
