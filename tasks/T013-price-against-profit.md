---
id: T013
title: See how many years of profit the price is, beside the last five years
phase: 3
track: full
depends: T012
status: building
branch: task/T013-price-against-profit
pr: 19
done:
waits:
spend: 0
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
- **Figure:** `profit_per_share`, diluted, chosen by the same rules as the others. It is not in the table of years and not in the material of the AI, so the stored baseline is untouched.
- **Calculation:** `calculations/valuation.py`, pure. Price of the day ÷ profit of one share of the last financial year whose report was out on that day, both in today's shares.
- **Splits:** the free source mixes real splits with spin-offs. A split counts only when the reports show it (a year moved by just that factor), or when it is a plain one after the newest report. Otherwise the years before it are left out, and the page says why.
- **Kind of share:** read from the marked words on the first page of the report (ticker, name of the share, number of shares). An ADR for several shares, a second kind of share the figure is not for, or a page that does not say: no number.
- **Rates:** a dollar profit against a shekel price uses the app's rate of that day.
- **Prices** now go back six years, because the oldest of the five years ends more than five years ago.
- **Indexes:** S&P 500 and TA-125 are read in the daily run and by `make refresh`, for T015. No screen shows them yet.
- **Migration 0013.** After an update the app needs one refresh; until then the page says so.
- **Tried on 150 real companies** (real figures and prices from this machine, a made-up first page): 131 have a number today; the rest say why (7 a loss, 3 more than 200 years, 3 an unsure split, 2 no profit, 4 no figures or prices). The other figures of these companies did not change.
- **Not tried yet:** the first pages of real reports, which need the owner's Mac.

## Review
Written by `reviewer`. Replace this text: either the line `No findings.` and what was checked, or the table alone, one row per finding. With `No findings.`, do not use the words blocker, major or minor. Status starts as `open`. The builder writes `fixed`, or `fixed in` and the commit.

| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.

## Outcome
Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
