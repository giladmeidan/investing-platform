---
id: T016
title: Find on Saturday what the floor looked at and chose by itself
phase: 3
track: full
depends: T015
status: todo
branch: task/T016-the-floor-brings-ideas
pr:
done:
waits:
spend:
---
# T016: The floor brings ideas

## Brief

Approved with the plan of phase 3 on 31 December 2026. Compare it with the code again when the task starts. Rules, marks and costs for every task of the phase: `docs/plan/phase-3.md`.

### Goal
The owner can open the app on Saturday and find what the floor looked at this week, what it chose and why, without having asked.

### In scope
- After the week's last close (first run of T010 from Saturday on), once a week, made up once if the Mac slept.
- Code first lists what is new for each company: announcements, reports, a price move beyond its usual size, the price against its own past, open ideas. Nothing new anywhere: no AI call.
- The scout (one Sonnet question) ranks at most two companies worth working out, each with its reason, or none. Those go through T014.
- After results or a large announcement, a company may be tried in the middle of the week, inside the same two a week.
- It does not propose a company with an open idea, or one rejected in the last 30 days without news.
- Automatic ideas stop when the month reaches 5 USD (a setting). The screen says so.
- The switch "Automatic runs" of T010 stops this too.
- Floor activity shows what was looked at and passed over.

### Out of scope
Companies that are not on the owner's list, news, any alert.

### Acceptance criteria
1. A quiet week makes no call, and says "nothing new".
2. Never more than two worked-out ideas a week, also after a long sleep and with the owner's button in use. Ideas the owner asks for do not count.
3. The 5 USD stop holds, and files, notes and Ask still work after it.
4. The reasons it gives name facts that are in its list. Code checks this.
5. On 10 invented weeks with a planted obvious choice, it is among the two at least 8 times, and in 5 weeks with nothing worth it, it chooses none at least 4 times.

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
