---
id: T015
title: See how each idea did since it was logged, and say if it was useful
phase: 3
track: full
depends: T014
status: review
branch: task/T015-the-record
pr: 23
done:
waits:
spend: 0
---
# T015: The record and your feedback

## Brief

Approved with the plan of phase 3 on 31 December 2026. Compare it with the code again when the task starts. Rules, marks and costs for every task of the phase: `docs/plan/phase-3.md`.

### Goal
The owner can see how each idea did since it was logged, also the rejected ones, and say whether it was useful.

### In scope
- Ideas screen: open, ended and rejected ideas, newest first.
- Since logging: the change of the price, and of the S&P 500 or TA-125 in the same days, both by code. It says that dividends are not counted.
- An idea ends when its "wrong if" is met, or its time is up. Code checks it in the daily run and writes an event with the figure or price that decided. The owner can also end one, with a reason.
- Tests that code cannot check show "you check", with a reminder at the date.
- Feedback: useful, not useful, already knew it. With it, one reason from a short list, and a free note.
- The reasons from the list, counted, go to the scout of T016. The free note stays on this computer and never goes to a model.
- A summary in numbers: logged, open, ended how, against the index. Under 20 ended ideas it says "too early to judge".

### Out of scope
Whether the owner bought, amounts, charts of the record, learning from results by a model.

### Acceptance criteria
1. Results worked out by hand for a rise, a fall, a split after logging, and a shekel share.
2. The logged price shown never changes after a split. The return is still right.
3. A "wrong if" met on a day when the Mac slept is found later, with the right day.
4. A missing or old price shows as such, and never ends an idea.
5. Rejected ideas have the same record, so the challenger can be judged too.
6. A changed mind about feedback adds a row and keeps the old one.
7. No test, log or question to a model holds the free note.

## Build log
Built on the branch of T014 (PR 21), in `floor/record` (new, Guarded in `land_check.py`), `calculations/record.py`, migration 0017 and a step "Ideas" in the daily run, after all reading and before the files. No AI, no cost.

Choices:

- A result needs today's reading of the logged day to fit the logged price within 0.5%, splits worked in. So a split that the source names before its prices show it gives no number, and ends nothing.
- "The same days": the index at the logged day and at the day of the share's close, or the last day before each with one. As long as the index is not read up to there, only the share's change is shown.
- Time is up only when a close of that day or later is there, so a holiday is told from a missing price. With a "wrong if" on a figure, the reports must have been read after the last day too.
- A report counts when it was filed in time and is about a later period than the newest one at the logging. Only what a period's own, first report said counts (`record/reports.py`), for growth and margin with all figures as that report left them. A period that only a report of 300 days later or more gives counts for nothing.
- How the tests stood is stored with the end, so the words beside them never change after it.
- The result of an ended idea is stored once, because Yahoo's prices go back six years only.
- The page works an end out by itself. Before the daily run stored it, it says so.
- "You check": a reminder on the day of the event, and 14 days before the time is up. It stays until answered, also after the time was up. "One happened" ends the idea.
- A split between the logged day and the day of the idea may be in the logged price already. Both readings are tried, and one must fit.
- A company taken off the list is read on (prices and reports) while an idea about it is unfinished. Otherwise the bad ones would never count.
- An owner's end takes the close of that day, so its result comes a day later.
- The note and the reason for ending are cleaned, limited to 1,000 characters, and in no log: the engine hides the values in its errors now (`hide_parameters`).
- The short list of reasons is mine: 3 for good, 4 for bad.

Changed outside the package: `GET /ideas` became `GET /record`, which holds the same rows with their record. `api.ts` can send a body, in the same words as in PR 20.

For whoever merges later: PR 22 also replaces the two rules about steps and sorts the steps into stages. The later migration must allow both `note` and `record`, and its `down_revision` must name the one before it.

The reasons are only counted; T016 is their first user. When a ticker changes, the old one gets no more prices and its idea stays open until the owner ends it. Should PostgreSQL refuse a feedback row, its own log would hold it; no input that the API lets through does that.

## Review
One reviewer, on a47c9c8, 31 Dec 2026.

| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|
| 1 | major | calculations/record.py `follow` | The logged price is in the shares of the day it was read, not of its own day. Read on the day of a split, before its close, it is divided already, and the split was counted again: never a number, never an end. | Closes of 9 and 10 June divided already, split 10:1 on 11 June, idea made that day: `not_comparable` for good. | fixed |
| 2 | major | record/look.py, daily/plan.py | A company taken off the list is read no more, so its idea stays open for ever, and the bad ones never count. | Idea on AAPL, then AAPL off the list: no step for it, and 81 days after `ends_on` still open. | fixed |
| 3 | minor | record/look.py `end_of` | When the last day lies over 14 days into a gap of the prices, the idea never ends. | Closes on 10 June, 20 August and 1 October, `ends_on` 11 September. | fixed |
| 4 | minor | record/look.py `price_of` | A close between the logged day and the day of the idea ends it before it existed. | Price of 10 June, made on 15 June, 79 on 11 June, test below 80. | fixed |
| 5 | minor | web components/record.tsx | Ending an idea that had ended already says nothing, and typed words are lost after a failure. | Press "End the idea" on such a card. | fixed |
| 6 | minor | record/page.py `record_of` | A test that nothing could answer loses that remark when the time is up. | Sales test, only 2025 read, prices past the end: tests `[None]`. | fixed |
| 7 | minor | record/look.py `measured` | An idea ended before the first new close says "No number yet" for good. | End it on the logged day. | fixed |

The session that built it checked each fix with a test of that case. Also fixed from the verifier's list: "now" beside a level became "when written", a word for ideas whose time is up but whose last price is missing, and the count in the header.

The separate reader, on d1d89b6 with real prices and reports, 31 Dec 2026: 54 of 54 ideas right on the whole way, and four findings.

| # | Severity | What is wrong | Status |
|---|---|---|---|
| 8 | major | A restated older period replaced what its own report said, and could end an idea as proved wrong, for good (BD's sales of 2025). A late look found another day, and the words beside a test could change after the end. | fixed |
| 9 | minor | After a split the price that decided read as the source's own price of that day. | fixed |
| 10 | minor | 4.479 below 4.48 was shown as 4.48. | fixed |
| 11 | minor | A single look long after the end can miss a quarter. Now all 12 quarters that are stored count, not only the 8 shown. | `LATER.md` |

Each fix has a test with invented figures. The reader checked them on 5844e96 with the real ones: 43,226 looks up to two years late, at 40 companies, all gave the day and the value of the period's own report, and 54 of 54 ideas were right again. No open finding.

## Verification

`verifier`, 31 Dec 2026, on a47c9c8, before the fixes above: a throw-away copy, invented prices and model, own numbers worked out by hand first. After the fixes: the tests of the record, the daily run and the ideas, and the browser journey.

AC1: met. KO 64 to 73.60, TSEM 48 to 39.60, AAPL 240 to 57 after 4:1, BEZQ 6.40 to 5.60 shekels.
`3 KO chg=0.15 idx=0.07 S&P 500` / `4 TSEM chg=-0.175` / `6 AAPL chg=-0.05 times=4.0` / `5 BEZQ.TA chg=-0.125 idx=0.16 TA-125`

AC2: met. The page still says 240 after the split, and a test "below 200" did not fire on 57.
`"price":{"value":"240","currency":"USD","day":"2026-09-01"}`

AC3: met. A dip of one day, looked at 12 weeks later. A second look ended nothing more.
`Looks(ended=5, failed=0)` / `7 | wrong_if | day 2026-10-07 | found_at 2026-12-31 | 59.1`

AC4: met. Time frames that were over, with an old and with no price: both stay open and say why.
`14 ZZOLD end=None chg=0.15 until=2026-11-12 old=True` / `13 ZZNOP end=None chg=None why=no_prices`

AC5: met.
`"rejected": {"logged": 2, "ended": 2, "how": {"wrong_if": 1, "time_up": 1}, "with_result": 2, "above_index": 1}`

AC6: met. Three answers through the web page, the last one pressed twice.
`1|3|useful|new_to_me` / `2|3|not_useful|too_risky` / `3|3|knew_it|`

AC7: met. With the log level DEBUG, notes and a reason sent through the page, and a company file written after that.
`log lines with notes: 0 (api, web, db)` / `record modules loaded by agents+llm: []`

The verifier did not try real prices and reports; the separate reader did (see Review). Not tried by anyone: a price that was really logged earlier, and a real split after a real logging.

## Outcome
The Ideas screen shows how each idea did beside its index, ends it on the right day, and takes the owner's feedback. No AI, no cost. Two rare cases are in `LATER.md`. Learned: a price belongs to the shares of the day it was read, not of its own day.
