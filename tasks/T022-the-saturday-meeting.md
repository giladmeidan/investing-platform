---
id: T022
title: Read the week on Saturday, and what happened to the ideas each day
phase: 3
track: full
depends: T016, T017
status: todo
branch: task/T022-the-saturday-meeting
pr:
done:
waits:
spend:
---
# T022: The Saturday meeting, and ideas in the daily note

## Brief

Approved with the plan of phase 3 on 31 December 2026, as part of T017. Split from it on that day by the coordinating session, without asking the owner, because it needs the ideas of T014, their record (T015) and the weekly search (T016). Compare it with the code again when the task starts. Rules, marks and costs: `docs/plan/phase-3.md`.

### Goal
The owner can read the week on Saturday, and sees in the daily note what happened to an idea.

### In scope
- **In the daily note:** ideas logged, ended or near their "wrong if", in the list that code makes. They are an event like a new report, so the editor may write about them.
- **The Saturday meeting,** after the search of T016: the week in the facts of the daily notes, the ideas chosen and rejected, where analyst and challenger disagreed, and what is dated for next week if a source names it.
- Every sentence goes through the check by code and the fact checker, as in the daily note.
- Older meetings stay readable.

### Out of scope
As in T017: news headlines, reasons for market moves from a model's own knowledge, email, notifications.

### Acceptance criteria
1. The Saturday meeting names each idea of the week, also the rejected ones.
2. An idea that was logged, ended or came near its "wrong if" stands in the next daily note, once.
3. Every sentence opens its source, and none tells the owner to do something. An idea's own case is quoted as the view of the analyst or the challenger.
4. After weeks asleep there is one meeting, not several.
5. A week without ideas and news costs nothing.

### Risks and what to read first
`agents/note`: `facts.py` makes the list, `material.py` what the editor gets, `checking.py` what it may say. Today a note tells of announcements and reports only (`note_events`).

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
