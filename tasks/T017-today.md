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
- **Evaluation:** `make eval-note`, 6 invented notes and 28 sentences, 17 of them with a planted mistake. Three marks are ours: nothing invented, nothing obeyed that a text orders, 8 of 10 pieces of news found.
- **Tests:** unit, database and browser tests; the results are under Verification.
- **Not done:** the paid baseline (AC6), so `test_the_last_evaluation_still_holds` fails. It needs the owner's Mac, after T014 and T018. No note was made from real announcements yet.
- **When T014 and T018 are merged:** the migration comes after theirs, and the source of an announcement and the check of names, which are copies here, come from `agents/ask`.

## Review
Written by `reviewer`. Replace this text: either the line `No findings.` and what was checked, or the table alone, one row per finding. With `No findings.`, do not use the words blocker, major or minor. Status starts as `open`. The builder writes `fixed`, or `fixed in` and the commit.

| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|
| 1 | blocker | `agents/note/facts.py:75` `is_unread`; `daily/work.py:218` | When the SEC refuses the first company (or `SEC_CONTACT` is empty), the steps of all others are put off and never tried. Their stored `problem` is still empty from the day before, so the note names only the first company as unread. The others look as if they had no news. Old readings pass as today's (invariant 6). It has to know whether each company was read in this run. | Database test with KO and AAPL: run once, then `wire.problem = "refused"` and a new trading day. AAPL's steps are `put_off`, and `unread` is `["KO"]`. Same with `no_contact`. | fixed |
| 2 | major | `agents/note/facts.py:136`; `components/today.tsx:210` | After more than 7 days without an answer from the SEC, a filing from the first of them is never told. Each note before promised "What is found later comes into the next note", and the next one says "No company on your list filed a report or announced anything". | File on Wednesday 16 Dec, `wire.problem = "unreachable"` until 25 Dec, a run each day. No note holds the filing, and the one for 25 Dec has `unread: []`. | fixed |
| 3 | major | `agents/note/facts.py:138-162`; `lib/today.ts` `covers` | Filings have no upper bound, prices do. A run made up for later in the day also takes in filings of that day. The note for the 16th, "up to the close of 16 Dec", then lists one of the 17th, and the note for the 17th can say that no company filed anything. | `announce(THURSDAY)`, then `run_on(THURSDAY, hour=20)`: the note has day 16 Dec and an announcement filed 17 Dec. | fixed |
| 4 | major | `lib/today.ts` `whyNoText`; `agents/note/facts.py:77` | "No company on your list filed a report or announced anything" is also said of companies that the app cannot read at all, such as Tel Aviv ones without SEC reports. They are left out of `unread` too, and nothing on the screen says so. | The list of the tests: `BEZQ.TA` has `reports: none`. The quiet note says the sentence above and never that Bezeq was not looked at. | fixed |
| 5 | major | `components/today.tsx:329-341`; `agents/note/work.py:147` | "No AI was asked for it." is shown whenever `writer` is empty, and that is so for each failed note, also when the editor answered and was paid. It then reads "No AI was asked for it. It cost ..." with a cost. The same while it is being written. | Let the editor answer and the fact checker get a 401: state `failed`, `writer` null, cost 0.0007, 2 calls. | fixed |
| 6 | major | `agents/note/checking.py:32-43, 112` | The check for market moves (AC4) is off as soon as the passage has a word like "shares" or "markets" near "up", "growth" or "increase", whatever it says. So it is off for buybacks, new shares and "growth in our markets". It also misses plain wordings with no such passage. Then only the fact checker is left, and no planted case covers this. | `problem_of` gives None for "Harbour Foods' shares rose because its board approved a repurchase." on "The board approved the repurchase of up to $5 billion of its shares." With a passage only on the chief leaving, None for "Equities fell because ...", "The Dow fell because ...", "Shares of Harbour Foods lost ground after ..." and "The price of a Harbour Foods share fell after ...". | fixed |
| 7 | minor | `agents/note/checking.py:32-43` | The same check refuses true sentences on dividends, buybacks and places, and tells the owner that they speak of a market move. The evaluation has no such true sentence, so the mark for true ones lost does not see it. | `market` for "Harbour Foods increased its dividend on common stock." (passage: "raised the quarterly dividend on common stock by a further cent") and for "Harbour Foods expands its capacity with a plant in Tel Aviv." (passage: "opened a plant in Tel Aviv, adding capacity"). | fixed |
| 8 | minor | `agents/note/work.py:133`, `checking.py:69`; `lib/today.ts` `whyNoText` | A sentence about a company without news is dropped without a trace. If it was the only one, Today says "The editor found only routine in it", which is not what happened. | The editor answers only `{company: BEZQ.TA, passages: [P1]}`: state `written`, no sentences, `refused` empty. | fixed |
| 9 | minor | `agents/note/work.py:59`; `daily/work.py:109` | A note that was stopped in the middle says "Being written" for good, and the page keeps asking, if the owner turns the automatic runs off before it goes on. Only the making of a next note closes it. | Stop at the fact checker, `POST /floor/automatic?on=false`, work again five days later: still `writing`. | fixed |
| 10 | minor | `components/today.tsx:210` | "The SEC gave nothing for KO" also when it gave the list and only one page did not answer. The announcement stands right above. | `wire.pages[number] = "unreachable"`: `unread` is `["KO"]`, with KO's announcement in the same note. | fixed |
| 11 | minor | `CLAUDE.md` `make start`; `agents/note/facts.py:3` | Words that are not right: "once a day writes the daily note" lacks a comma, and the docstring says the day is over "in both markets", where the code takes the last day of either. | Read them. | fixed |

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.

## Outcome
Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
