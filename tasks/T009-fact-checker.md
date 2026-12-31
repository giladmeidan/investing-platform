---
id: T009
title: See what the fact checker corrected or took out, and what it caught
phase: 2
track: full
depends: T008
status: building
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
`apps/api/floor/agents/judging.py` holds what code makes of the checker's answers, `graph.py` three new steps (judge, correct, judge again), `prompts.py` two new questions (version 4). The reader's and the writer's questions did not change. Migration 0008 only adds: a run's `doing`, a file's `checker`, the quotes of each sentence, and two tables for what the checker refused.

Choices:
- One sentence is one question and one saved step. So the checker never sees another sentence or its passages, and a stopped run pays nothing twice.
- Only "supported" stands. "Partly" goes back too, since most mistakes in T008's real files were of that kind.
- Every quote must stand in the passage, whole words and whole numbers. For a table a quote may also come from the lines above it, but one must be from the table itself.
- A sentence with only our own figures has no passage. Code has checked all its words, so the checker is not asked, and the page counts it apart.
- A refusal or a cut-off answer about one sentence counts as not supported. A lost connection or a limit stops the run, and there is no file.
- "A part with nothing left" also counts when the check by code emptied it. Before, such a part was shown as "Nothing here". Three tests of T008 had such a part and got one more good sentence each.
- The analyst gets the passages for its one new try, not only the facts. A sentence that comes back unchanged is taken out without asking again.
- What was taken out is kept in a table of its own, so nobody takes it for part of the file.
- Advice is a separate yes or no in the checker's answer.
- "One-fourth" is now compared by code, like "a quarter".

The marks (`evals/checks.yaml`): 85 sentences, 28 true, 13 with a wrong number and 44 with another mistake. Code lets all 44 and 8 of the 13 pass, so the marks are the checker's own. A true sentence counts as lost at the first no, although in a file it gets one more try.

Not done yet: the real marks, the new baseline and the real files. They cost money and wait for the owner's yes. Until then the gate fails on the baseline, as it should.

## Review
Written by `reviewer`. Replace this text: either the line `No findings.` and what was checked, or the table alone, one row per finding. With `No findings.`, do not use the words blocker, major or minor. Status starts as `open`. The builder writes `fixed`, or `fixed in` and the commit.

| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.

## Outcome
Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
