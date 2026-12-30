---
id: T004
title: See prices and charts for US and Tel Aviv companies
phase: 1
track: full
depends: T003
status: done
branch: task/T004-prices-and-charts
pr: 6
done: 2026-12-30
waits:
spend: 0
---
# T004: Prices and charts

## Brief

### Goal
The owner sees where each share stands today and over time, in the right currency. (Exit criteria 2, 4, 5)

### In scope
1. A `Prices` interface with a reader for Yahoo's chart data, and a fake.
2. Stored daily prices for five years, and the dollar-shekel rate, each with currency and reading time.
3. The company page: last price with its date, change over a day, a month and a year, and a chart with 1 month, 1 year and 5 years.
4. The Companies list: last price, day change, and "old" when the price is older than the last three weekdays (a setting).
5. A choice to see prices in the share's own currency or in the other one.

### Out of scope
Live prices, trading volume, indicators, valuation, alerts, indices, scheduled refresh.

### Acceptance criteria
1. Each example company shows a last price and a chart for the three periods.
2. A Tel Aviv price is in shekels. One is compared by hand with another public page and matches.
3. Days without a value are left out: no zero, no drop in the chart, and changes use the nearest earlier real price.
4. A share split does not appear as a crash: the chart uses adjusted prices, and the last price is the real one.
5. A share with less than a year of history shows "not enough history", not a number.
6. When Yahoo fails or changes its answer, the last prices stay with their date, the page says so, and the other companies still refresh.
7. Converting uses the rate of the same day, or the last one before it, and shows which date.
8. No real price series is in the repository.

### Files likely touched
`apps/api/` (`sources`, `companies`, `calculations`, a migration), `apps/web/` (company page, list), `docs/process/gotchas.md`

### Tests
Unit: agorot, missing days, splits, changes, converting. Database: repeating a refresh, one source failing. Browser: change the chart period. Samples are invented, in the real shape.

### Risks and what to read first
- ADR-004 and `gotchas.md`. The source is unofficial and may stop: everything outside its reader must work without it.
- An error of 100 times is the likely one. Check the currency in the answer, never guess from the ticker.
- Market closing days differ. The "old" label must not cry wolf on a weekend.

### Questions for the owner
None.

## Build log
Built in the project thread itself, as T001 to T003 were. Reviewer and verifier are separate.

**How a price is chosen** (`apps/api/floor/sources/yahoo_answers.py`)
- The unit comes from the answer: `USD`, `ILS`, or `ILA` divided by 100. Any other is refused.
- Left out: days without a value, days without sales that repeat the price before them or slip to a hundredth of it, and a day whose market has not been closed for 30 minutes.
- A change of 50 times or more from one day to the next is a change of unit. So is a split that was not worked into the older prices. What is before it is left out and the page says so. In the first five days after it the whole answer is refused, because either side could be the wrong one.
- "Adjusted" is for splits, not for dividends, so that a point in the chart is a price people know. The page says so.

**Other choices**
- A share and the dollar are both a `price_series`, stored and refused by the same code. Refresh deletes nothing: the page uses only rows of the last good reading, because older ones may be from before a split.
- An answer that lost its newest or most older prices, changed currency, or moved 50 times as a whole is refused. If the source stays with it for seven days, it is believed, because then ours is the wrong one. Another doubtful answer starts the seven days again. An answer of less than five days never is: that is a share taken off the market.
- Yahoo's day of the dollar rate ends up with the value at which it began, so it is stored under the day before. A value waits until its day has been over for 18 hours, because before that it can still be a later one. So the newest rate can be two days older than the price, and the page shows its date.
- Changes in the other currency are between converted prices, each at its own day's rate. A price or rate is used in place of a missing day for at most 14 days. The chart's line breaks where prices are missing for longer.
- The choice of currency is on the company page. The list shows each share's own currency.
- The careful request code of the SEC reader moved to `sources/web.py`; both readers use it.
- Guarded files changed: `Makefile` and `CLAUDE.md` (what refresh does), `docs/process/gotchas.md`, `compose.yaml` (two settings) and `scripts/test_stack.sh`, which now also keeps the tests away from Yahoo.
- No new dependency.

**Tried on 228 real tickers** (30 December 2026: 150 US, 78 Tel Aviv), which gave 148 and 73 histories; Yahoo has nothing under the other seven. 35 had splits or spin-offs, and none shows as a jump. Four Tel Aviv shares jumped 100 times inside their history, which the rule above now catches. Closed days repeated the old price. Two shares taken off the market answered with one day.
**Compared**
- Nine companies listed in both places: the Tel Aviv price in dollars against New York's, about 976 days each. The middle ratio is 1.000 to 1.002, the extremes 0.89 and 1.22. No unit error on any day. Both sides are from Yahoo.
- Bezeq with other public pages: Investing.com gives 724.2, 723.7 and 743.0 agorot for 20 and 15 October and 24 September 2026, Google Finance 780.00 for 1 June. The app has 7.242, 7.237, 7.43 and 7.80 shekels.
- The dollar rate with exchange-rates.org, 61 days of September, November and December 2026: 0.03% apart on average and 0.05% at most. As Yahoo dates it, it was 0.63% and 1.96%. The separate reader found that and gathered the days.
- The separate reader compared US closes with other public pages, 33 days: all equal.
- Ten years of 232 Tel Aviv shares, replayed as one refresh a week for five years with the reader's script: no right answer was refused for lost older prices. The 21 shares it refused for a week or two at a time had a real change or slip of the unit.

**Not done, or not verified**
- When Yahoo rewrites a day of the dollar rate was not seen, only that it had after 18 hours (`LATER.md`).
- 8 of 232 Tel Aviv shares, very thin ones, slip to a hundredth also on days with sales. They lose older prices, and the page says so.
- A wrong unit that is the same in the whole first answer cannot be seen by code. It would show as a price 100 times off.
- Yahoo may change or stop at any time. Not run on a Mac.

## Review

| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|
| 1 | major | `apps/api/floor/companies/price_page.py:138` (list), `:97` and `:109` (page) | The series and its prices are read in separate queries. If a refresh is stored in between, the time of the reading is the old one, and the only rows that still carry it are days the new answer no longer has: the oldest. The screen then shows a price from about five years ago as the last price, until it is opened again. | Store five years ending 28 December, then store five years ending 29 December between `series_of` and `current`: the last price is of the oldest day, in the list and on the page. Without any staging, reading the list's price for 15 s while refreshes ran nonstop gave it 5 times in 847. | fixed |
| 2 | major | `apps/api/floor/companies/price_reading.py:117`, `:124`, `:75` | A refusal against what is stored never ends, and the owner has no way out of it. If the first answer had the wrong unit and the source then corrects all of it, the wrong price stays and every right answer is refused. The same happens for a changed currency, and to a share whose history the source now starts later: refused for up to five years. | 400 days at 0.07, then every later answer at 7: `odd` at each try for 210 days, and 0.07 is still shown. Or 1,800 days, then answers that start 300 days before their last day and grow: `odd` for four years. Built examples; not seen in the real answers. | fixed |
| 3 | minor | `apps/api/floor/sources/yahoo_answers.py:168` | A split that was worked in, on a day of a real large fall, is taken for one that was not. The share is refused for some days, then loses all prices from before the split. | 100, 100, then 81 with a 3-for-2 split that day: `odd` with four days, cut with five. The same for a 2-for-1 split and a fall of 30%. | fixed |
| 4 | minor | `apps/api/floor/companies/price_reading.py:120` | Any new split, however small, turns off the check for another unit. | 400 days at 10, then the same at 1000 with a split dated after the last stored day: accepted, and 1000 is shown. | fixed |
| 5 | minor | `apps/api/floor/companies/price_reading.py:114` | An answer that lost up to seven of the newest days is stored as a success. The last price goes back in time, and nothing says so. | 400 days ending 29 December, then 400 ending 22 December: no problem reported, and the last price is of the 22nd. | fixed |
| 6 | minor | `apps/api/floor/sources/yahoo_answers.py:107` | Volume 0 does not always mean a closed market. On 7 November 2022, 22 May 2023 and 19 May 2025 nearly all Tel Aviv shares tried have volume 0 and a new price, so real prices are left out. The line in `gotchas.md` is not true for them. | In the saved real answers, look for days with volume 0 whose price differs from the day before. | fixed |
| 7 | minor | `apps/api/floor/refresh.py:80` | One "refused" ends the whole run, so the companies after it are not refreshed. Criterion 6 says that they are. Stopping may be wise, but the brief does not say it and the build log does not name it. | `refresh_all` with the dollar answering `refused`: no company is asked for its price. | fixed |
| 8 | major | `apps/api/floor/sources/yahoo.py`, `dollar_of` | Found by the separate reader. Every dollar rate had the date of the day after it (criterion 7). | "3.3169 of 29 Dec" was the close of 28 December. Against another public source: 0.63% off on average, up to 1.96%. | fixed |
| 9 | minor | `apps/api/floor/sources/yahoo_answers.py` | Separate reader. A slip to a hundredth for two or three days without sales, then back, cost a thin share its history. | Prices 700, 710, 7.1, 7.1, 710 with no sales at 7.1: refused, later cut. | fixed |
| 10 | minor | `apps/api/floor/companies/price_reading.py` | Separate reader. A thin share whose oldest prices are more than 14 days apart was refused for up to a week. | The oldest day leaves the five years, and the next price is weeks later. | fixed |
| 11 | minor | `apps/api/floor/companies/price_reading.py` | Separate reader. A second, different doubtful answer was believed after seven days. | 400 days at 10, then at 1000, and a week later at 9000: accepted. | fixed |

## Verification
Verifier, 30 December 2026, before the review's findings were fixed. What changed after that is marked "After the fix" and was run by the building session. App: `make start` (project verify-t004, invented prices). Real Yahoo data: the API on 8121 with a built web app. Failures: own API, `PRICES_URL` at a fake Yahoo, invented series.

AC1: met. Four companies, real data, 1 month / 1 year / 5 years, chart points: AAPL, KO, TSEM 22 / 252 / 1254; BEZQ.TA 23 / 244 / 1020.
`AAPL year USD 343.4 2026-12-29 old= False [(-0.001, '2026-12-28'), (-0.0422, '2026-11-27'), (0.2544, '2025-12-29')]`
Clicking period and currency changed the chart; arrow keys read single days. 1280 and 390 wide: no sideways overflow.

AC2: met. The page says `ILS 7.31 on 30 Dec 2026`; stored 7.314, and 7.311 for the 29th. Another day than the build log's:
https://ng.investing.com/equities/bezeq-ord gives `731.4`, `+0.3(+0.04%)`, `As of Dec 30, 2026` (agorot). Also 9, 13, 19 October and 9 September match stockanalysis.com (732.0, 707.5, 715.0, 780.00).

AC3: met. Fake answer with nulls, zeros, a day without sales, the month's target day and the newest day missing:
`AAPL ?span=month ... ('119.9693', '2026-12-28' ... 'M', (0.0028, '2026-11-26') ... AAPL month min/max 119.6322 119.9693 zeros 0`
Real BEZQ: no Sundays before 2026 (Yahoo has none, see gotchas), so those days are absent from the chart.

AC4: met. 222 saved real answers, 35 with splits: close over close across each split date is 0.73 to 1.11.
`NVDA split 2024-06-10 before 120.888 on 121.79`. No example company split in these five years.
Fake 4-for-1 not worked into older prices: `n 40 ... cut True`, year "not enough history". The other four years leave the screen.

AC5: met. A series of 100 days shows:
`Year | not enough history`, Day and Month shown.

AC6: met after a fix. In the first run one case failed: a refusal stopped `make refresh`.
slow (3 s limit), 500: `unreachable`. 429: `refused`. 404, empty result: `unknown_ticker`. HTML, empty body, renamed field, redirect, USD to ILS or EUR, x100, one day: `odd`. Each time: `('119.9847', '2026-12-29' ...)` and `read` unchanged.
Page: `The price refresh of 30 Dec 2026, 18:28 UTC failed. ... What you see is from ...`; list: `last refresh failed`. Dollar failing: said, old rates used.
With AAPL answering 500, dollar, KO, TSEM and BEZQ.TA updated. But on 403 or 429 `make refresh` stops, and the rest are not tried:
`AAPL prices: Yahoo refused; the last ones stay` / `Stopped, so that Yahoo is not asked again. Try later.`
The page's Refresh is per company.
After the fix: a refusal no longer stops the run. `test_the_whole_list`: with the dollar refused, `BEZQ.TA prices: updated` is the last line.

AC7: met. `USD 2.21 on 30 Dec 2026, at 3.3169 shekels a dollar of 29 Dec 2026` (no rate yet for the 30th; 7.314 / 3.31685 = 2.2051).
AAPL in shekels: 343.4 x 3.31685 = 1139.006, shown `ILS 1,139.01`. Year change of BEZQ in dollars by hand: -1.10%, as shown.
After the fix of finding 8 that same value is dated 28 Dec, the day it closed. `YahooPrices(Settings()).dollar()` on the evening of 30 December ends with:
`Close(day=datetime.date(2026, 12, 28), value=Decimal('3.31685'))`

AC8: met. Tracked files hold no price series; test answers are built in code. The branch is one commit; `make private secrets` pass. Single real prices are quoted in this file and one web test.

Also tried
- Database 0002 with a company, report and figure, then `make start`'s prepare: `after version 0003 {'companies': 5, 'reports': 1, 'figures': 1}`. The company not on the list is hidden; figure 123 unchanged; a second run is fine.
- Four refreshes of one share at once: four `{"problem":null}`. `?span=bogus&currency=EUR` shows the default; an unlisted ticker says nothing is there.
- Old: with the last three days removed, list and page show `old`. A Tuesday price is not old on Friday and is old from Saturday.
- Database stopped, then API stopped: the company page and list say which is not answering.
- `make test` 312 and 26 passed; `make test-database` 44 passed; `make journey` 10 passed.

Definition of done, not yet met
- `make refresh` here ends with an error for want of `SEC_CONTACT` (prices do update).
- "Every limit is a setting": `price_reading.py` has 7 days, 31 days, 60 months and half as fixed numbers; `CLEAR_SPLIT` too. After the fix they are settings, except the five years that every source gives.
- Not checked: a Mac; US prices and the rate against a second source. After the fix, each review finding has a test that shows it (the two majors against a real PostgreSQL), and the 228 real answers were read again: the same histories, the same four cut.

## Outcome
- A company opens to its last price, the change over a day, a month and a year, and a chart for three periods, in dollars or shekels. The list shows the last price, its day change and "old". Tel Aviv companies have them too.
- Refresh and `make refresh` read prices from Yahoo beside the reports. One source failing never stops the other.
- `LATER.md`: the owner's first real refresh showed how often quarterly cash flow is missing.
- Learned: the source's own unit can be wrong inside one series. Only real answers from many shares showed it. A date in an answer can be wrong too: the separate reader found it with a second source. A check that refuses needs a way out, or it keeps the wrong price for good.
- Next: T005, news.
