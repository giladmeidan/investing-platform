---
id: T007
title: Read a report's main parts inside the app
phase: 2
track: full
depends: T006
status: building
branch: task/T007-report-text
pr: 11
done:
waits:
spend:
---
# T007: The words of a report, not only its figures

## Brief

Approved with the plan of phase 2 on 30 December 2026. Compare it with the code again when the task starts. Rules for every task of the phase: `docs/plan/phase-2.md`.

### Goal
The owner can open a company, choose "Annual report", and read its business, risks and management parts inside the app, each with a link to the original. No AI and no cost.

### In scope
- Reading the newest annual report (10-K or 20-F), and the newest quarterly one (10-Q) if it is later, from the SEC's public archive, through the careful reader in `sources/web.py`.
- Cutting it into its parts, and the parts into numbered passages that never change once stored. A later agent points at these numbers.
- A plain reading page. The report's own page code is never shown as code.
- Migration for reports' parts and passages.

### Out of scope
Tables as data (figures stay from T003), pictures, exhibits, forms 8-K and 6-K, search.

### Acceptance criteria
1. For a 10-K: business, risk factors and management's discussion are found, begin and end in the right place, and are not the table of contents.
2. For a 20-F the matching items are found under their own numbers.
3. A part that is not found, or is only a reference to another document, says so. Nothing is guessed.
4. Every passage opens the original report. Reading the same report again changes no passage number.
5. Slow, refused, cut, very large and odd answers keep the last text and say what failed.
6. Hidden text in the page is left out, and script or link tricks do nothing.
7. The SEC's pace and contact rules hold across this reader and the figures reader together.
8. At least 40 real reports of different kinds (bank, utility, drug maker, software, foreign issuer, small company): the share with all parts right is reported, and each failure is one of "not found", never a wrong part.
9. The size of each report in tokens is measured, and the cost estimate of the plan is corrected from it, before T008 makes any paid call.

### Risks and what to read first
The riskiest task that has no AI: report pages have no fixed structure. `www.sec.gov` refused every request without a contact address (403, tried from a cloud machine on 30 December 2026), so real reports are read on the owner's Mac, where the contact already is. Never put a contact in a cloud session, and never look for a way around the refusal. Read `gotchas.md`, "Machine" and "Data sources", and the retro.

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
