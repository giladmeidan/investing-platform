---
id: T012
title: Read what a company announced since its last report
phase: 3
track: full
depends: T010
status: todo
branch: task/T012-announcements
pr:
done:
waits:
spend:
---
# T012: Company announcements

## Brief

Approved with the plan of phase 3 on 31 December 2026. Compare it with the code again when the task starts. Rules, marks and costs for every task of the phase: `docs/plan/phase-3.md`. It also starts only after T011, the missing company figures, is merged.

### Goal
The owner can open a company and read what it announced since its last report, inside the app. No AI.

### Why
A company file knows only the last report. Results, forecasts, new managers, large contracts and deals come first in an announcement (forms 8-K and 6-K). For Israeli companies listed in the US, quarterly results stand nowhere else. No agent may read the news, so this is how the floor learns what is new.

### In scope
- A source behind an interface, with a fake: the list of 8-K and 6-K, and the text of the main page and its press releases (exhibits 99).
- The last 12 months at the first reading, then only new ones, in the daily run of T010 and with Refresh. Stored once, never changed, as numbered passages like those of T007.
- What kind it is, from the 8-K's item numbers. For a 6-K: "not stated".
- On the company's page: date, kind, title, and the text with a link to the original.
- Several filings of the same day stay separate. An announcement without readable text is listed as such.

### Out of scope
Any AI, proxy statements, insider sales (form 4: `LATER.md`), the Tel Aviv exchange, taking figures out of the text into our own tables.

### Acceptance criteria
1. Example companies with 8-K and with 6-K show their announcements of the last 12 months, each opening the original.
2. A press release in an exhibit is read, not only the cover page.
3. Pictures, PDFs, very large or odd files are listed and say "text not readable". Nothing is guessed.
4. A second reading the same day stores nothing twice and stays within the SEC's request limit.
5. Hidden text and text that talks to a machine is treated as in T007.
6. The SEC refusing or being offline keeps the old ones and says from when they are.
7. A company listed only in Tel Aviv says why it has none.
8. A reader who did not build it tries at least 100 real announcements of companies the build log does not name, on the owner's Mac.

### Risks and what to read first
Some 6-K are 100 pages of accounts. The rules for finding text were hard in T007 (six major faults found by the separate reader): ask the owner's project for that reader's test generators, which are kept outside git.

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
