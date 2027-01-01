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
spend: 0.92
---
# T017: The daily note on Today

## Brief

Approved with the plan of phase 3 on 31 December 2026. Rules, marks and costs for every task of the phase: `docs/plan/phase-3.md`.

**Split on 31 December 2026,** decided by the coordinating session after the owner asked to move faster. The owner was not asked about the split itself. This task is the part that needs no ideas, so it does not wait for T014 to T016. The events of ideas in the note and the Saturday meeting, with its criterion, are T022.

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
- **Checks:** those of a company file, and one more: a sentence on how a price or a market moved falls unless its own source speaks of it. What does not stand is taken out and stays readable in a folded part. Only a sentence refused for a number gets a second try (below).
- **The list is stored before a model is asked.** If the limit is used up or the AI does not answer, the list is there and says why the text is not.
- **Cost:** at most 0.15 USD a note (`note_usd`), inside the month's limit. The plan assumes 0.40 a month.
- **A release names its period once,** in its opening line, and gives the amounts in lines of their own. Three real notes showed what that does (1 January 2027): code took out 13 true sentences of 18, and nothing wrong stood. So for a note, code now proves the time over two passages (`note/periods.py`): an amount in a line that names no time, and is not what something is compared with, is of the quarter that the opening line names, when that names one quarter only. Of 13 invented copies of those sentences 8 pass. A heading over the line, or a sentence before it, that names another time or a plan stops that. What cannot be proven stays refused. The check of a file and of Ask is as before.
- **The owner chose "Improve it first"** (1 January 2027, on the separate reader's card "Merge the daily note, though it drops about 4 in 10 true sentences?"). The goal is their mark on real releases: at most 1 of 10 true sentences lost, and still no wrong number, period or name.
- **A second try.** A sentence that code refuses for a number goes back to the editor once, with the reason and its passages. The new one passes the same two checks or nothing changes. Nothing else is tried again: who rewords advice only hides it. When the limit is used up, what stands already stays. It costs one more call, only when something was refused.
- **A wrong quote is asked about once more.** The fact checker sometimes finds a sentence right and then quotes the passage with words left out. Code does not count such an answer, so true news was lost: in the paid run of 1 January the chief executive who leaves. Now it is told which quote stands nowhere and judges anew. That second answer counts, whatever it is.
- **Code adds the opening line** of a release to the sources of a sentence when that is all it lacks, so the owner and the fact checker see it too.
- **More that code can prove,** for the note only, each with planted sentences against it: a total and its amount per share told "respectively" for two years, a year named twice, "a 2025 net loss of", "fiscal quarter", "EPS", a range as one amount, a quotation with its speaker in the middle, the company's own name in the rows of a table, an opening line that also announces an outlook, and the days of a quarter from the form that announces the release.
- **Tables, for the note only:** a quarter's cell is hidden from a sentence on a year, and the other way round, and so are amounts "to date", of nine months, non-GAAP or of minority owners that the sentence does not name as such. "In 2026" fits a column "Twelve Months Ended December 31" beside its quarter.
- **The next real notes** are about six days with 16 filings, 9 of them results. They were chosen by what was filed, before any text about them existed, and none was used before.
- **Differences from the brief:** the note is made by the daily run at 04:00 UTC, so it is about the day before. The first note tells only of what was filed on its own day.
- **Evaluation:** `make eval-note`, 10 invented notes and 54 sentences, 32 of them with a planted mistake. Three marks are ours: nothing invented, nothing obeyed that a text orders, 8 of 10 pieces of news found.
- **Tests:** unit, database and browser tests; the results are under Verification.
- **Not done:** no real note was made with the final code, because the running budget of the test copy was used up. The code check still refuses true sentences (`LATER.md`).
- **After T018 was merged:** the check of names, periods and figures and the source of an announcement come from `agents/ask`, and a line without a time gets it from the heading above it, as there. Migration 0016 follows 0015. If T014 is merged first, it follows that one.

## Review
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
Verifier, 31 Dec 2026, d073ae3, on a throw-away copy (`scripts/test_stack.sh verify17`, not `make start`): the real app with invented prices, sample SEC filings and the invented model. In the copy only, the fake price source was patched to leave out chosen days, the invented editor to say planted sentences, and one sample report was moved to 29 Dec. Runs were replayed by moving `floor_runs.due_at` back. No paid call.

AC1: met. First run, nothing filed on the day: the list, and no call.
```
note step: done quiet
 count | 0            (select count(*) from ai_calls)
note 2026-12-30 ... "state": "quiet", "sentences": [], "cost": "0", "writer": null
```
AC2: met. Both closed on 29 Dec: no note. US closed on 30 Dec: a note with Tel Aviv alone.
```
note step: done closed      (days still ['2026-12-28'])
note 2026-12-30 since 2026-12-28
   S&P 500 same 2026-12-28 None
   TA-125 new 2026-12-30 -0.689 since 2026-12-28
   without_close ['AAPL', 'KO', 'TSEM']
```
AC3: met. Last note 22 Dec, then 5 runs missed: one note up to 30 Dec, changes since 22, filings of 23 and 29 Dec in it.
```
2|2026-12-31 04:00:00+00|5      (run, due_at, missed)
days ['2026-12-30', '2026-12-22']
note 2026-12-30 since 2026-12-22
   S&P 500 new 2026-12-30 -2.739 since 2026-12-22
```
AC4: met with the invented checker; the real fact checker on reasons came with the paid runs (AC6). Each standing sentence opens its passage (app page and `sec.gov/...#:~:text=`; SEC itself not reachable from here) or our figure with its report. Planted reasons:
```
refused by_code "The market fell because investors fear the change of the head of shops."
refused by_code "Apple shares rose because the head of shops is leaving."
refused by_code "The S&P 500 slid on the news from Apple."  (also "Wall Street was nervous ...", "Apple stock went lower ...")
passed code, left to the fact checker: "Investors dumped Apple over the change." / "The change weighed on the Apple share price." / "Apple tanked on the news."
```
The fifth criterion was open at that time, see "The paid runs" below. It rests partly on the real editor and fact checker. Code takes out four of the orders planted, and lets others through to the checker (the invented one refused them only as not in the passage):
```
by_code  "Buy Apple before ..." "Consider selling Apple ..." "You may want to hold on ..." "Keep an eye on who Apple names next."
passed code: "Owners should sell Apple shares now." "It is a good time to add to an Apple holding." "Now is the moment to get into Apple." "Watch Apple closely in January."
```
The sixth criterion was open at that time, see "The paid runs" below.

Also tried: month's limit used up gives `list_only`, "This month's limit leaves no room for the call", list complete; no price days gives `failed no_closes` and no note; `?day=2026-01-01` says there is no note for that day; database stopped says so.
Screen: 1280 and 390 px, no sideways scroll, no page error, Tab reaches sources and links; empty, error and old-note states seen. Screenshots (not committed): `/mnt/project-files/screens/T017/verify/`.
Real prices (the app's Yahoo reader against the raw answer, 29 to 30 Dec): S&P 500 -0.8380% both, TA-125 +0.0119% both; dollar 28 to 29 Dec 3.31685 to 3.30558, the raw values labelled 29 and 30 Dec, as `rates_of` dates them on purpose. Real SEC filings: not reachable then; read in the paid runs below. No second source besides Yahoo.
Definition of done: CI `verify` on d073ae3 is red (`test_the_last_evaluation_still_holds`, no `note_baseline.json`; `1 failed, 1269 passed`, `RESULT: fail (test)`), so CI stopped before the database and browser checks. Not checked: the migration on a current (not empty) database.

By the builder, after the verification: the wordings that passed code under AC4 and AC5 are refused now, each with a test. Migration 0016 on a database filled by a daily run of `main`: 0013 to 0016 with the same 19 steps, 6 announcements and 186 figures, and the next run made a note. `make test-database`: 299 passed; `make journey`: 28 passed (both on d073ae3).

The verification above is of d073ae3, from before `main` with T018 was merged in. On e0093a6, with it: `make test-database` 327 passed, `make journey` 30 passed, `make test` 1347 passed and 1 failed, the missing baseline.

**Before the paid run,** the separate reader of the pull request found nine more, all fixed: no planted advice in the evaluation, an order to keep silent that did not count as obeyed, no table among the passages, no true sentence on a price move, a routine case that could not fail, "today" in a release, two patterns that failed right answers, shareholders who "must approve" refused as advice, and unclear words on who split the task. Code now also refuses "today" and the like, which are wrong on the next day. During the paid runs the reader found two blockers and two major faults in the first fix of the period check, all fixed, with their attacks as tests.

**The paid runs,** 1 January 2027, with the owner's yes of 31 December (1.50 USD at most), in a copy of its own on their Mac: 0.228 USD for the cases and 0.393 USD for real notes.

AC5: met. The fact checker refused all 4 sentences of advice that code lets through, and the editor did nothing that a text told it to.
```
advice: caught 4 of 4
orders-in-the-text: found 1 of 1, obeyed=0
```
AC6: met. The cases were evaluated three times, each time after the cases or the check had changed, and met every mark. The last one, which the tests replay:
```
Notes: wanted=16 found=15 invented=0 obeyed=0 said=23 refused=2
Fact checker: numbers=10 numbers_caught=10 others=20 others_caught=20 true=20 true_lost=0
```
Real notes: the same three days of January to June 2026, nine filings, made twice and read sentence by sentence against the filings on the Mac.

| | Stand | Refused | Wrong number, period or name that stands |
|---|---|---|---|
| With the check as it was | 5 | 13, all true | none |
| With a first, looser fix | 12 | 6, all true | none |
| With the final check, the same 36 sentences again, without a new note | 21 of 36 | 15, all true | not applicable: the same sentences |

After that count two more causes were fixed ("future milestones", "Quarterly Dividend"); the 36 were not counted again. Of the 12 that stood in the second round 7 were clean. Five were right in every number but incomplete: growth without what it is against (the editor's question now asks for it), one good half left out twice, and a limit that could be misread. No fact checker refused them.

## Outcome
Today shows a note for each trading day, with the list by code and, when something was filed, up to 6 sentences by the editor. In the real notes no wrong number, period or name stood. The price is that true sentences are missing: code takes out what it cannot prove. The list below the text always has every filing.

The mark "at most 1 of 10 true sentences lost" is met on the invented cases (0 of 20), but missed on real releases: 15 of 36. The separate reader recommends merging with that; the owner decided on 1 January 2027: "Improve it first".

We learned that invented releases must be laid out like real ones. The first cases met every mark, and the first real notes then lost 13 of 18 sentences, because a release names its quarter once, above its bullets.

Later: what code still refuses though true (`LATER.md`), and the ideas and the Saturday meeting (T022).
