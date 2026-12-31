---
id: T013
title: See how many years of profit the price is, beside the last five years
phase: 3
track: full
depends: T012
status: review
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
- **Calculation:** `calculations/valuation.py`, pure. Today: the price ÷ the profit of one share of the newest financial year in the reports. Past years: the price at the end of the year ÷ the profit of that same year. Both in today's shares.
- **Splits:** the free source mixes real splits with spin-offs. A split counts only when the reports show it (a year moved by just that factor), or when it is a plain one after the newest report. Otherwise the years before it are left out, and the page says why.
- **Kind of share:** read from the marked words on the first page of the report (ticker, name of the share, number of shares). An ADR for several shares, a second kind of share the figure is not for, or a page that does not say: no number.
- **Rates:** a dollar profit against a shekel price uses the app's rate of that day.
- **Prices** now go back six years, because the oldest of the five years ends more than five years ago.
- **Indexes:** S&P 500 and TA-125 are read in the daily run and by `make refresh`, for T015. No screen shows them yet.
- **Migration 0013.** After an update the app needs one refresh; until then the page says so.
- **Tried on 150 real companies** (real figures and prices from this machine, a made-up first page): 131 have a number today; the rest say why (7 a loss, 3 more than 200 years, 3 an unsure split, 2 no profit, 4 no figures or prices). The other figures of these companies did not change.
- **Tried on 75 real first pages of 47 companies**, on the owner's Mac. One was dangerous: a foreign company that marks its sign beside its own share, though the traded one stands for five. Now such a page gives no number. A word split by code is read whole now. Several foreign companies stay without a number, because their pages do not say it clearly.

## Review
| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|
| 1 | major | `apps/api/floor/sources/report_cover.py:81` | Criterion 4: an ADR for a hundred shares counts as one for a single share. After "representing one" any word may follow that is not in the list of parts of a share, so "hundred", "thousand", "and one-half" and "twenty-fifth" pass. The number shown is then wrong by that factor. The tests only have small numbers and digits. | `stands_for("American Depositary Shares, each representing one hundred ordinary shares")` gives `one`. So do "one thousand Class A ordinary shares", "one and one-half ordinary shares" and "one twenty-fifth ordinary share". All must be `several` or `unknown`. | fixed |
| 2 | major | `apps/api/floor/sources/report_cover.py:51` | Criterion 4: a named security without a marked sign is thrown away, also when it is an ADR for several shares. If the sign is marked only beside the ordinary shares of a foreign company, which are listed there "not for trading", the page itself says that the traded unit is ten shares, and the app takes it as one. The code had the words that make it uncertain, and does not keep them. A second name in the same context is lost in the same way (line 45, `setdefault`). | `cover_of` on a page with the title "American Depositary Shares, each representing ten Ordinary Shares" (context a, no sign), the title "Ordinary Shares" (context b) and the sign ABC (context b): one security is left, and `share_of("ABC", ...)` gives `one`. | fixed |
| 3 | major | `apps/api/floor/companies/text_reading.py:116` | What is read from a first page is stored for good, also when it is empty or wrong. `ReportCover` has no edition of the rules, and `save` skips it when one is there. Raising `RULES`, which `gotchas.md` gives as the way after a change to the rules, fetches the report again and still keeps the old first page. No real first page was tried yet, so the first fault in `cover_of` is likely to be found on the owner's Mac, after they are stored. Then these companies stay without a number, or with a wrong one, until their next report. | `save` a report with an empty `Cover()`, raise `RULES`, `save` it again with "Common Stock" and 5 shares: `is_stored` was false, so it was read again, but the stored first page is still empty. | fixed |
| 4 | minor | `apps/api/floor/sources/sec_answers.py:408` | A profit per share a thousand times too large is only noticed when the report also gives the diluted shares and `NetIncomeLoss`. Without one of them it is taken as right. In the 150 real companies about 15% of the annual values (978 of 6,728, all years) have nothing to check them with, Exxon's among them. There is no lower limit for the result either, so the page would say "0.0 years of profit". | `per_share(year(2023, 5000))` of `test_sec_answers.py`, without `shares`, gives `{"2023": "5000"}`. | fixed: under half a year of profit there is no number |
| 5 | minor | `apps/api/floor/companies/valuation_page.py:232` | With two kinds of shares, a sum that fits within 10% does not show that each kind has the same part of the profit. A small second kind can earn several times as much a share and hardly move the sum, and then its number is wrong. `kinds_of` also counts by name, so two signs that are both called "Common Stock" are one kind, and nothing is checked. | 100 shares of A with 8 each and 1 share of B with 40: profit 840, divided by 8 is 105, against 101 on the first page, 4% off. Both kinds are shown with 8. And `kinds_of` of two signs with the title "Common Stock" is 1. | fixed for two signs with one name; the uneven kinds are in LATER.md |
| 6 | minor | `apps/api/floor/companies/valuation_page.py:146` | A split counts as plain when one side is 1, whatever the other is. A spin-off written as 1.281 for 1 is then taken as a certain split after the newest report, and the profit is divided by it. Yahoo wrote all of the ones tried as 1281 for 1000, so this was not seen, but the comment in `valuation.py` promises more than the code holds. Whole numbers only would do. | `Split(day, 1.281, plain)` as line 146 makes it from 1.281 and 1, half a year after the newest report: `unsure_days` is empty. From 1281 and 1000 it holds the day. | fixed |
| 7 | minor | `tasks/T013-price-against-profit.md`, Build log | The log says that the price of a day is divided by the profit of the last year "whose report was out on that day". For the five past years the code takes the year that ends on that day, whose report was not out. The code fits the brief and the page says so, in the fourth sentence of its small print. But today's number uses a profit up to a year or more old, so for a growing company it looks high beside its own five years. Correct the log, and say it to the owner. | `test_a_company_without_splits`: the price of 30 December 2025 is divided by the profit of 2025, from the report of 20 February 2026. | fixed |
| 8 | minor | `apps/web/components/valuation.tsx:36` | When the last price is old, the large number at the top does not say so. Only the small mark in the first row of the table does. The day stands below the number, but nothing says that it is too long ago. | Show `<Valuation>` with `today.price.old` true: "old" stands once, in the table. | fixed |

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.

## Outcome
Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
