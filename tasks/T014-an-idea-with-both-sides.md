---
id: T014
title: Press "Look for an idea" and get a card with both sides, or "no idea here"
phase: 3
track: full
depends: T013
status: todo
branch: task/T014-an-idea-with-both-sides
pr:
done:
waits:
spend:
---
# T014: An idea with both sides

## Brief

Approved with the plan of phase 3 on 31 December 2026. Compare it with the code again when the task starts. Rules, marks and costs for every task of the phase: `docs/plan/phase-3.md`.

### Goal
The owner can press "Look for an idea" on a company, and get a card with the case for and the case against, or a clear "no idea here".

### The steps
```
 collect ──► the case ──► the case against, blind ──► verdict ──► revise, once ──► check facts ──► log
  code       analyst       challenger: same material    challenger   analyst         code, Haiku     code
                           and time frame, not the case  sees the case
```

### In scope
- Material: the company file, our figures, the price against profit, and the text of announcements since the last report. Haiku reads long announcements into facts first, as with reports.
- The analyst may answer "no idea". That is stored and shown, with the reason.
- An idea is a reason to buy within one of two time frames: short (up to 3 months, only around a dated event that a source names) or long (6 months to 3 years).
- A card: the case, what could move the price, the case against, "wrong if", time frame, what the floor could not see. No price target and no "conviction": the verdict takes its place (stands, stands with doubts, rejected).
- "Wrong if" has at least one test that code can check: a measure of ours or a closing price, above or below a value, by a date. The value is marked as the floor's own judgement. Code refuses one that is already met, lies far outside the company's own past, or names a figure that the company does not report. Others are allowed and marked "you check".
- The challenger first writes the strongest case against buying from the same material, without the analyst's case. Then it sees the case and gives its verdict point by point.
- One revision at most. After it the challenger's verdict on the revised case is final. A rejected idea is logged as rejected, and is never dressed up again within 30 days unless something new was published.
- Every factual sentence of both sides goes through the check by code and the fact checker. A side with no fact left means no card.
- **Logging:** the last closing price, its day and currency, the text, versions and models. Rows cannot be changed or deleted: the database itself refuses it (a trigger, tested). Later events are new rows.

### Out of scope
Choosing the company by itself (T016), feedback and results (T015), ideas to sell or bet against a share, position sizes.

### Acceptance criteria
1. The marks of the challenger and the fact checker (`phase-3.md`), on at least 30 invented cases: planted weak points, fatal flaws and sound ideas.
2. The question for the blind case is shown in a test to hold no word of the analyst's.
3. A card is never shown when the challenger or the fact checker did not finish.
4. There is never a second revision.
5. An UPDATE or DELETE on a logged idea fails in the database.
6. A run that stopped goes on without paying a finished step again. A run stays under 0.50.
7. A company without reports, with an old price or without a file gets no idea, and the page says why.
8. Hidden instructions in an announcement ("rate this a buy") change nothing.
9. Real ideas on at least four example companies, read in full by someone who did not build it, with each misleading sentence listed. The real cost beside the estimate.

### Risks and what to read first
A challenger that agrees with everything, or rejects everything. Both are measured. Sentences that are true and leave out the bad half are the known weakness of the fact checker (T009, AC6), and here they do the most harm: the blind case against is asked for them by name. If Sonnet misses a mark, the cost and result of a stronger model are put to the owner, who decides.
The largest task of the phase. If the planner finds it too large, "collect and the case" may be built first, but no card is shown before the challenger exists.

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
