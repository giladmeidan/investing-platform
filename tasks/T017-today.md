---
id: T017
title: Read each trading day what is new about the companies
phase: 3
track: full
depends: T013
status: building
branch: task/T017-today
pr: 22
done:
waits:
spend: 0
---
# T017: The daily note on Today

## Brief

Approved with the plan of phase 3 on 31 December 2026. Rules, marks and costs for every task of the phase: `docs/plan/phase-3.md`.

**Split on 31 December 2026,** when the owner asked to move faster: this task is the part that needs no ideas, so it does not wait for T014 to T016. The events of ideas in the note and the Saturday meeting, with its criterion, are T022.

### Goal
The owner can open Today and know in two minutes what is new about their companies.

### In scope
- **The note, on trading days** of either market, in the daily run. Code puts together: both indices, the dollar rate, the largest moves among the owner's companies, new announcements and reports.
- The editor (Sonnet) writes at most 6 sentences on top, only when there is a new announcement or report. Otherwise only the list is shown, with no AI and no cost.
- Every sentence goes through the check by code and the fact checker.
- Older notes stay readable. One made up later says for which day it is.
- It says why the market moved only if a source of ours says so. Usually none does, and it says nothing.

### Out of scope
Ideas and the Saturday meeting (T022), news headlines in the text, reasons for market moves from a model's own knowledge, email, notifications, rates and inflation.

### Acceptance criteria
1. A day without news: the list, and no call in the ledger.
2. Holidays: no note when both markets were closed, and the right one alone when one was.
3. After three days asleep there is one note, not three.
4. Every sentence opens its source. A sentence with a reason for a market move without one is taken out (planted cases).
5. No sentence tells the owner to do something.
6. The editor and its fact checker are evaluated on invented cases, and the baseline is stored.

## Build log
- **Where:** `agents/note`, a step `note` in the daily run after everything was read and before the files, `GET /today`, migration 0016 (it only adds).
- **The day of a note** is the last one that is over in a market with a close that no note told of. No new close in either market: no note. When an index could not be read, the step fails and the next run makes up for it, so a failed reading never looks like a holiday.
- **After a pause** one note covers the time since the last one. Each index, share and the dollar is compared with the close that an earlier note told of, so the changes of the notes join without a gap. The dollar has its own day, because its rate settles later.
- **An announcement or a report is told once;** the database refuses a second time. One that the app finds late, up to 7 days, comes into the next note.
- **The editor never gets a price.** So it cannot join a price to a piece of news. It gets the text of new announcements (45,000 characters at most, shared equally) and our figures of a new report.
- **Checks:** those of a company file, and one more: a sentence on how a price or a market moved falls unless its own source speaks of it. What does not stand is taken out, not corrected, and stays readable in a folded part.
- **The list is stored before a model is asked.** If the limit is used up or the AI does not answer, the list is there and says why the text is not.
- **Cost:** at most 0.15 USD a note (`note_usd`), inside the month's limit. The plan assumes 0.40 a month.
- **Differences from the brief:** the note is made by the daily run at 04:00 UTC, so it is about the day before. The first note tells only of what was filed on its own day.
- **Evaluation:** `make eval-note`, 6 invented notes and 26 sentences, 16 of them with a planted mistake. Three marks are ours: nothing invented, nothing obeyed that a text orders, 8 of 10 pieces of news found.
- **Tests:** unit, database and browser tests; the results are in the pull request.
- **Not done:** the paid baseline (AC6), so `test_the_last_evaluation_still_holds` fails. It needs the owner's Mac, after T014 and T018. No note was made from real announcements yet.
- **When T014 and T018 are merged:** the migration comes after theirs, and the source of an announcement and the check of names, which are copies here, come from `agents/ask`.

## Review
Written by `reviewer`. Replace this text: either the line `No findings.` and what was checked, or the table alone, one row per finding. With `No findings.`, do not use the words blocker, major or minor. Status starts as `open`. The builder writes `fixed`, or `fixed in` and the commit.

| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.

## Outcome
Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
