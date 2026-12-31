---
id: T011
title: See the cash flow and operating profit that were missing
phase: 2
track: full
depends: T003
status: review
branch: task/T011-missing-figures
pr:
done:
waits:
spend: 0
---
# T011: The missing company figures

## Brief

The owner chose this on 31 December 2026 as a small addition to phase 2, beside T010. No AI call.

### Goal
The table of quarters has a cash flow for each quarter, and a company that names no operating profit has one, wherever its reports give it beyond doubt.

### In scope
1. Cash flow of a second or third quarter: the months since the start of the year without those up to the quarter before.
2. Operating profit where no report names one: profit before tax without other income and expenses, only when sales without the report's own costs give the same amount.
3. The page marks both as calculated, and opens to the two figures and their reports. A company file's sources do the same.

### Out of scope
Fourth quarters, other names for cash flow (both in `LATER.md`), other missing figures, any change to the questions put to a model.

### Acceptance criteria
1. Second and third quarters have a cash flow when the reports give both parts, with the right value.
2. A part that is missing, or was restated by a later report while the other was not, leaves the quarter "not found".
3. A figure that a report gives itself is never replaced by a calculated one.
4. An operating profit is calculated only with the proof of the costs. With interest or anything else in between it stays "not found".
5. A calculated figure is marked, and both its parts open their reports.
6. The parts are stored like other figures: report, period, currency, reading time. Refreshing twice adds no copies.
7. The migration deletes nothing and changes no row.
8. Tried on many real companies, and some values compared with a second source.

### Risks and what to read first
A wrong figure that looks right. "Data sources" in `docs/process/gotchas.md`; `sec_answers.py`.

### Questions for the owner
None.

## Build log
Built in the project thread, which also wrote the brief after measuring the gap on 152 real companies.

- **Stored:** the parts, as their reports give them: span `to_date`, and measures `profit_before_tax` and `other_income`. The calculated figure itself is not stored: `companies/page.py` works it out each time, as it does growth and margin.
- **When the parts fit** (`of_one_season`): reports of the next year repeat both times and may restate them one after the other. The shorter time must have been known when the longer one was last given, and the longer one not be a season newer.
- **The proof** (`profit_parts`): every cost line of `COSTS` that the report uses is counted. If one is also inside another, or a line is missing, the sums differ and nothing is shown. A later report with other values and no proof makes the figure missing.
- `Value.id` became `Value.ids`: a calculated value rests on two stored figures.
- Only the newest quarter's values that a file's writer gets can change, not the questions. The stored evaluation is unaffected: its cases have figures of their own.
- After the update a company shows the new figures from its next refresh on.

**Tried on 152 real companies** (SEC data of 31 December 2026, not kept here).
- Cash flow, last 8 quarters of each: 1,134 of 1,143 have one, 765 of them calculated. The 9 others lack a part in the SEC's data (a report gave only another name, or gave nothing).
- Quarters that companies also give themselves were hidden and calculated: 630 of 640 the same, 9 not found, 1 different by 3 million of 2,807, where the report itself does not add up. The company's own value is shown there.
- Operating profit: 1 company gains it, a large drug maker, in all its years and quarters. For companies that name one, it was hidden and calculated: 35 the same, none different, all others "not found".

**Compared with a second source,** the drug maker's own press releases on its results: 2025, 2024, the third quarters of 2026 and 2025. All 4 operating profits are equal.

## Review
Written by `reviewer`. Replace this text: either the line `No findings.` and what was checked, or the table alone, one row per finding. With `No findings.`, do not use the words blocker, major or minor. Status starts as `open`. The builder writes `fixed`, or `fixed in` and the commit.

| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.

## Outcome
Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
