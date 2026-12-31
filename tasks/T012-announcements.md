---
id: T012
title: Read what a company announced since its last report
phase: 3
track: full
depends: T010
status: building
branch: task/T012-announcements
pr:
done:
waits:
spend: 0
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
Built 31 December 2026, without AI and without cost.

**What works.** A company's page lists what it announced since its last report, then "earlier" ones of the last 12 months, each with date, kind, title and the original. A click opens the text: the main page and each exhibit 99, in numbered passages. The daily run, Refresh and `make refresh` read new ones. Floor activity names the companies with new ones.

**Where.** `sources/filings.py` (what the SEC's pages mean, pure), `sources/sec_announcements.py` (reader and samples), `companies/announcement_reading.py` (what is stored), `companies/announcement_page.py` (what is shown), migration 0012 (four tables; the check on step names is made again with `announcements` in it, nothing is deleted).

**Choices.**
- The filing's index page says which file is an exhibit 99. A type that is missing or odd is not guessed from a file name.
- All or nothing: an announcement is stored in one go, with every page, or tried again. One that keeps failing is given up after 3 different days, and is still listed.
- The first reading takes 365 days. Later ones begin where the last ended, so a pause leaves no gap.
- One company's reading ends after 45 seconds and says how many are left. The daily step goes on until none is left.
- A refusal by the SEC, a missing contact or no connection ends the reading, and counts as no try.
- The title is the first real heading of the press release. If there is none, the kind stands there.
- An announcement filed on the day of the last report counts as "since".
- Pictures on a page are counted, and the page says that they are not read.
- Both SEC addresses share the pace that T007 set, at most 4 requests a second.

**Different from the brief.** Nothing left out. "Not stated" is the kind of a 6-K.

**Checked.** Unit tests 143 passed; database tests 246 passed; web tests 61 passed; the browser journey opens an announcement, an unreadable exhibit and a company without any. Screens looked at, at 1280 and 390 wide.

**Not done.** No real announcement was read yet: `www.sec.gov` refuses without a contact, so that waits for the owner's Mac. The form of the SEC's index page is known from its description only, and must be confirmed there first. Announcements already stored are not read again when the rules change (`LATER.md`).

## Review
Written by `reviewer`. Replace this text: either the line `No findings.` and what was checked, or the table alone, one row per finding. With `No findings.`, do not use the words blocker, major or minor. Status starts as `open`. The builder writes `fixed`, or `fixed in` and the commit.

| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.

## Outcome
Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
