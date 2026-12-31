---
id: T013
title: See how many years of profit the price is, beside the last five years
phase: 3
track: full
depends: T012
status: done
branch: task/T013-price-against-profit
pr: 19
done: 2026-12-31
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
- **After the verification** at `fbcc8f3`: marks inside marks are read, the text around the names of the shares counts and not the start of the file, the heading "American Depositary Shares" in every 20-F's contents does not count, "Depositary Receipts" and "CDIs" do, and a last price from before the year ended gives no number.
- **Tried on real first pages of 124 companies**, on the owner's Mac. One was dangerous: a foreign company that marks its sign beside its own share, though the traded one stands for five. Now such a page gives no number. A word split by code is read whole now. Several foreign companies stay without a number, because their pages do not say it clearly. In the last run no ADR for another number of shares was taken for one share.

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
| 9 | major | `apps/api/floor/sources/report_cover.py`, `FOR_ONE` | Found by the separate reader: ADRs of which several together stand for one share counted as one, and so did a title that names a second thing behind the share. | `stands_for("American Depositary Shares, two of which represent one ordinary share")` gave `one`. | fixed |
| 10 | minor | `apps/api/floor/sources/report_cover.py`, `is_share` | Found by the separate reader: "Common Stock Purchase Warrants" passed as a share. | `stands_for("Common Stock Purchase Warrants")` gave `one`. | fixed |

## Verification
Verified on 31 December 2026 at `fbcc8f3`, on a cloud machine. The app: `make build`, then `scripts/test_stack.sh verify13 "api web"` (throw-away copy: sample reports of the example companies, invented prices). "Refresh" was pressed for each before looking; losses, splits, kinds of shares and old prices were made by changing rows of that copy. Not `make start`. SEC pages cannot be reached from here: no real first page was read by the verifier. The builder tried 75 on the owner's Mac.

AC1: met. Four real companies (SEC figures and Yahoo prices stored by the app's own readers, with a made-up first page). Each sum was worked from the raw answers, not from the app, and equals what `valuation_page_of` gives.
```
NVDA 10 for 1 on 10 Jun 2024, between the years 2024 and 2025. Year 2022: report 3.85, /10 = 0.385
  2022 22.84/0.385=59.3247  2023 20.365/0.17=119.7941  2024 61.031/1.19=51.2866
  2025 142.62/2.94=48.5102  2026 187.67/4.9=38.3       today 136.67/4.9=27.8918
  app: today 27.8918, past 38.3 48.5102 51.2866 119.7941 59.3247; 2022 ('3.85','0.385',[('2024-06-10','10','1')])
WMT  3 for 1 in 2024, years end in January. The later report gives 2022 as 1.62 (4.87 before), so it is not divided again
  28.7675 33.7723 28.8394 40.7303 43.641, today 123.3/2.73=45.1648 (app the same)
KO   no split: 59.21/2.25=26.3156  63.61/2.19=29.0457  58.93/2.47=23.8583  62.26/2.46=25.3089  69.91/3.04=22.9967  today 94.11/3.04=30.9572 (app the same)
AAPL years end in September: 24.6203 27.9299 37.4655 34.244 37.9811, today 339.98/8.98=37.8597 (app the same)
```
A dollar profit against a shekel price (the price rows of KO set to ILS): `ILS 86.90 / 3.05 / 3.04` = app `9.37230`; `129.37 / 4.53 / 2.46` = app `11.60915`. The page shows "at 3.0500 shekels a dollar of 28 Dec 2026".

AC2: met. AAPL rows changed, then the page and `GET /companies/AAPL/valuation`.
```
End of 2025 | USD -1.50 | not meaningful: a loss
End of 2024 | USD 0.02  | not meaningful: hardly any profit
End of 2023 | not found | profit per share not found
newest year -2 -> None loss; 0.001 and 0.04 -> None near_zero; deleted -> top: "profit per share not found"
```
Lowest and highest then count only the numbers ("Lowest of 2 years").

AC3: met. A row added to `price_splits` for KO.
```
1281 for 1000 on 2023-06-12: 2025, 2024, 2023 have numbers; 2022, 2021 "left out, see below"
10 for 1 on 2024-06-10 (no report shows it): 2023, 2022, 2021 left out
1281 for 1000 on 2026-11-16 (after the newest report): today and all years left out
2 for 1 after the newest report: kept, "USD 3.04 in the report, before 2 for 1 on 2 Mar 2026", today 57.2
page: "Something like a split happened on 12 Jun 2023, and this app cannot match it to the reports for certain. ... So the years before it have no number."
```

AC4: met. Real first pages are in the block below; the other lines are from the throw-away copy. TSEM's stored first page changed.
```
ADS each representing ten / one hundred / one and one-half / one-fifth  -> why several, no number
"American Depositary Shares" alone                                      -> unknown_share
ADS each representing one Ordinary Share; plain "Ordinary Shares"       -> 44.8
plain title, but the page's text speaks of ADSs                         -> unknown_share
two kinds: 113,633,000 shares on the page -> 44.8; 1,000,000 -> two_kinds
sign not on the page -> unknown_share; no first page -> no_cover
```
Added by the builder from the last run on the owner's Mac, 31 December 2026 at `f1a4b45`, newest 10-K or 20-F of 124 companies:
```
one      84: 72 shares listed directly, 12 ADRs for exactly one share. No ADR for another number.
several  11: ADRs for another number.
unknown  29: 26 ADRs whose marked name does not say it, and 3 plain shares without marks. No number is shown.
```
The limits that the verifier found with invented pages ("Depositary Receipts", "CDIs", a page far into the file) were closed after `fbcc8f3` and have tests. No number is shown for an ADR even if its report gave the profit per ADR.

AC5: met as "shown beside the number"; the price itself opens nothing. Each row has the price, its day, the profit per share and its year. The profit per share links to its report (6 rows, 6 links, `title="From the 10-K of 3 Nov 2026"`, a click opened a new tab at sec.gov; after a split the link is on the figure "in the report"). The top number names the price day and the year; lowest and highest name their year, which is a row. The price and its day are text, not a link.
```
KO, Today: USD 86.90 (30 Dec 2026) | USD 3.04 of 2025, link to its report | 28.6
KO, End of 2021: USD 124.85 (31 Dec 2021) | USD 2.25 of 2021, link | 55.5
```

AC6: met. By the separate reader at `5c7722b`, 31 December 2026: SEC figures and Yahoo prices read by the app's own readers, against the diluted profit per share on Yahoo's statement pages. The first page was a made-up one; the first pages of 124 real reports are under AC4.
```
112 companies, 439 yearly values with a second one: 438 agree within 1 cent or 1%
the other: WDC 2026, app 24.28, second 26.92. The 10-K says 24.28 diluted and 26.92 basic, so the app is right
no profit per share in the app, but in the second source: CWEN 2025, LEN 2025, and Visa and Berkshire for all years
among them: 35 with a split or spin-off since 2021, 57 with a newest year that does not end in December,
  two kinds of shares (GOOGL, FOXA, NWSA, HEI, BF-B, MKC, UAA), foreign (AER, NXPI, FERG, ICLR, SHOP, LOGI, TSEM, CAMT)
replayed as the app stood 1 to 420 days after each split or spin-off: 639 numbers shown, none wrong; the rest left out with a reason,
  and 115 with nothing later to check them against
seven shares also traded in Tel Aviv: the shekel price at the day's rate gives the same years of profit, except where the two closes differ
```
The fix of findings 9 and 10 was read at `7f8747d` and tried on 58 names of shares. It can only turn a number into no number, so the runs above still hold.

Screen:
- 1280 and 390 wide: the table fits at 390 (`page: 390, win: 390, tableScroll: 390`). Tab reaches the table and the 6 links, each with an outline.
- Empty: "No profit per share yet. Refresh reads it, ...", "There are no prices yet. Refresh reads them.", "The prices were stored before this app kept a list of splits. ...", a currency without a rate.
- Loading: "Reading from the database."; during Refresh the button says "Reading" and cannot be pressed.
- Error: API stopped, "This company cannot be read, because the app's API is not answering."; database stopped, the same for the database. It came back after a restart. The note for a failure of this one request alone was not made to happen.
- Old data: "the price of 10 Dec 2026 [old] against the profit of 2025", and "old" in the table.
- Six screenshots, example companies, in `/tmp/verify13/` on the cloud machine (not kept in git): aapl-laptop, aapl-narrow, aapl-loss, ko-unsure, tsem-unknown, ko-old-narrow.

Tried beyond the brief:
1. Choosing ILS on the share price above: the section stays in dollars and each value says USD. Nothing wrong.
2. Refresh after the rows were broken: KO's prices and splits were read again and the numbers came back.
- Seen, minor: with no price since 10 Jan 2025 the top still shows "42.3 years of profit", a price from before the profit's year ended, marked "old". Nothing limits how old a price may be there.
- Seen, outside this task: `/companies/aapl` in small letters says "No such screen".

Definition of done:
- CI on `fbcc8f3`: `verify completed success`, `GitGuardian Security Checks completed success` (`make verify` was not run again here).
- Migration 0013: ran on an empty database (the copy) and from 0012 with a stored series (`0013 [('OLD', None)] 0`). Upgrading deletes nothing.
- `private_files.py`: "none of the 324 tracked files is private". `tasks.py check`: 18 task files valid. The new limits are settings with defaults.
- AC6, also "someone who did not build it compared with a second source" for the data source: done, see above.

## Outcome
A company's page shows how many years of profit its price is, today and at the end of each of the last five years, with the lowest and the highest, and what each was calculated from. Where code cannot know, it shows why and no number.
Compared with a second source for 112 companies by the separate reader, who also merged it.
In `LATER.md`: profit per share under other names, prices around a spin-off, kinds of shares with an uneven part of the profit, what an ADR stands for when only the text says it.
Learned: a source's list of splits is not only splits, and the marked words of a report can contradict its text. Both were seen only on real data.
