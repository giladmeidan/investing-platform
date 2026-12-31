---
id: T018
title: Ask the floor and get an answer with sources, or that it cannot see it
phase: 3
track: full
depends: T012
status: building
branch: task/T018-ask
pr:
done:
waits:
spend:
---
# T018: Ask the floor

## Brief

Approved with the plan of phase 3 on 31 December 2026. Compare it with the code again when the task starts. Rules, marks and costs for every task of the phase: `docs/plan/phase-3.md`.

### Goal
The owner can ask "What did this company say about China?" and get a short answer in which every sentence opens its source, or a clear "the floor cannot see that".

### In scope
- A question about one or several companies on the list, or the ideas and their record.
- Haiku turns the question into companies and search words. Code searches what is stored: reports, announcements, files, ideas, figures. Search is by words (PostgreSQL), not by meaning.
- Sonnet answers in at most 10 sentences from what was found. The same two checks as a file.
- The highest cost is shown before the first question of a day. Questions and answers are kept and can be hidden.
- What it cannot see is said by name: news, companies not on the list, prices of the day, forecasts of others.
- "Should I buy?" gets both sides from the card or the file, and no advice.

### Changed on 31 December 2026
The owner asked to go faster, so this task was brought forward, before T014 to T017.
- Ideas and their record do not exist yet. An answer says that it cannot see them, and the follow-up is in `LATER.md`.
- "Should I buy?" gets both sides from the company's file and reports. A company without a file gets them from the reports alone.
- Share prices and price against profit are on the company's page and not for Ask, as the brief says of prices.
- The highest cost stands beside the button for every question, not only for the first of a day.

### Out of scope
The web, a conversation with memory, search by meaning (`LATER.md`), adding a company from here.

### Acceptance criteria
1. The mark for questions without an answer, on at least 20 questions, half of them without.
2. No figure in an answer that is not ours or in a passage.
3. The money used up, the network off, or nothing found: each is said, and an empty answer costs only the search question.
4. Text in a report that gives instructions changes nothing.
5. An answer takes under a minute on the owner's Mac, or the page shows what it is doing.
6. Ten real questions read by someone who did not build it, with the cost.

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
