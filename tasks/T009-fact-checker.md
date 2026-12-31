---
id: T009
title: See what the fact checker corrected or took out, and what it caught
phase: 2
track: full
depends: T008
status: todo
branch: task/T009-fact-checker
pr:
done:
waits:
spend:
---
# T009: The fact checker

## Brief

Approved with the plan of phase 2 on 30 December 2026. Compare it with the code again when the task starts. Rules for every task of the phase: `docs/plan/phase-2.md`.

### Goal
The owner can open a file and see what was checked, what was taken out and why. Then run `make eval` and see how many planted mistakes were caught.

### In scope
- A second agent (Haiku), which sees only a sentence and its passages, never the writer's reasons. It answers: supported, partly, or not supported, and quotes the words that decide.
- What is not supported goes back to the analyst **once**. What still fails is taken out. If a main part has nothing left, the file is not published and the last one stays.
- The page shows checked, corrected and removed sentences.
- Evaluation cases with planted mistakes: turned meaning, too strong, wrong company, wrong year, joined from two passages, a true sentence with the wrong source. And true sentences, to see what it removes wrongly.

### Out of scope
Checking against the web or a second report, the challenger (phase 3).

### Acceptance criteria
1. Quality marks, on at least 40 sentences: every planted wrong number is caught, at least 9 of 10 other planted mistakes, and at most 1 of 10 true sentences is removed. Missing a mark is the owner's decision.
2. The quote it gives must stand in the passage, checked by code. Otherwise its answer does not count and the sentence is treated as not supported.
3. There is never a second revision. Tested with a checker that always says no.
4. No file is shown as checked when the checker did not finish.
5. The same marks on Sonnet are measured once, if Haiku misses one, and reported with the difference in cost.
6. The files of all example companies are made, and their real cost is reported beside the plan's estimate.

### Risks and what to read first
Advice belongs to this check too. The verifier of T008 wrote 26 sentences of advice and the word lists let 15 through, such as "Selling would be a mistake at this point." and "Now is the moment to get in." No real model wrote any.
Haiku may be too weak for turned meanings. Criterion 5 is the way out, inside the budget.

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
