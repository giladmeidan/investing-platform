---
id: T017
title: Read the daily note and the Saturday meeting
phase: 3
track: full
depends: T016
status: todo
branch: task/T017-today
pr:
done:
waits:
spend:
---
# T017: Today and the Saturday meeting

## Brief

Approved with the plan of phase 3 on 31 December 2026. Compare it with the code again when the task starts. Rules, marks and costs for every task of the phase: `docs/plan/phase-3.md`.

### Goal
The owner can open Today and know in two minutes what is new, and on Saturday read the week.

### In scope
- **The note, on trading days** of either market, in the daily run. Code puts together: both indices, the dollar rate, the largest moves among the owner's companies, new announcements and reports, ideas logged, ended or near their "wrong if".
- The editor (Sonnet) writes at most 6 sentences on top, only when there is a new announcement, report or idea event. Otherwise only the list is shown, with no AI and no cost.
- **The Saturday meeting,** after the search of T016: the week in the same facts, the ideas chosen and rejected, where analyst and challenger disagreed, and what is dated for next week if a source names it.
- Every sentence goes through the check by code and the fact checker.
- Older notes stay readable. One made up later says for which day it is.
- It says why the market moved only if a source of ours says so. Usually none does, and it says nothing.

### Out of scope
News headlines in the text, reasons for market moves from a model's own knowledge, email, notifications, rates and inflation.

### Acceptance criteria
1. A day without news: the list, and no call in the ledger.
2. Holidays: no note when both markets were closed, and the right one alone when one was.
3. After three days asleep there is one note, not three.
4. Every sentence opens its source. A sentence with a reason for a market move without one is taken out (planted cases).
5. The Saturday meeting names each idea of the week, also the rejected ones.
6. No sentence tells the owner to do something.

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
