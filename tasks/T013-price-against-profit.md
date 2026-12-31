---
id: T013
title: See how many years of profit the price is, beside the last five years
phase: 3
track: full
depends: T012
status: todo
branch: task/T013-price-against-profit
pr:
done:
waits:
spend:
---
# T013: The price against the profit

## Brief

Approved with the plan of phase 3 on 31 December 2026. Compare it with the code again when the task starts. Rules, marks and costs for every task of the phase: `docs/plan/phase-3.md`.

### Goal
The owner can see on a company's page how many years of profit its price is, and how that compares with its own last five years. No AI.

### Why
"It is a good company" is no idea. The question is what the price already expects. The app has prices and profits and never puts them together.

### In scope
- Diluted profit per share as a new stored figure, chosen by rules like the others, with its report.
- Price divided by profit per share of the last financial year, today and at the end of each of the last five years. Calculated by code, in `calculations`.
- The splits between a report and today are worked in, on one side only. A dollar profit against a shekel price uses the app's own rate of that day.
- The page shows today's number, the lowest and highest of the five years, and what it was calculated from.
- Our own index series: S&P 500 and TA-125, read with the prices, for the record of T015.

### Out of scope
Forecasts, profit "as adjusted" by the company, price targets, a comparison with rivals, `ifrs-full` companies.

### Acceptance criteria
1. Worked out by hand for four example cases, one with a split between two of the years.
2. A loss, a missing year, or a profit near zero shows "not meaningful" or "not found", never a number.
3. When a split cannot be placed for certain, the older years are left out and the page says why.
4. A share that stands for several ordinary ones (an ADR) is not shown unless the report's figure is for the same unit. If code cannot know, it is not shown.
5. Every number opens the figures and the price day it came from.
6. A reader who did not build it compares at least 60 real companies with a second source, among them recent splits, two share classes, foreign issuers and odd year-ends.

### Risks and what to read first
The most dangerous figure so far: a wrong split gives a number that looks right. Read "Data sources" in `gotchas.md` and the retro of phase 1.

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
