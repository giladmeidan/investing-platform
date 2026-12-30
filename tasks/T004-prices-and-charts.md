---
id: T004
title: See prices and charts for US and Tel Aviv companies
phase: 1
track: full
depends: T003
status: review
branch: task/T004-prices-and-charts
pr:
done:
waits:
spend:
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
- Left out: days without a value or without sales, and a day whose market has not been closed for 30 minutes.
- A change of 50 times or more from one day to the next is a change of unit. So is a split that was not worked into the older prices. What is before it is left out and the page says so. In the first five days after it the whole answer is refused, because either side could be the wrong one.
- "Adjusted" is for splits, not for dividends, so that a point in the chart is a price people know. The page says so.

**Other choices**
- A share and the dollar are both a `price_series`, stored and refused by the same code. Refresh deletes nothing: the page uses only rows of the last good reading, because older ones may be from before a split.
- An answer that lost its newest or most older prices, changed currency, or moved 50 times as a whole is refused.
- Changes in the other currency are between converted prices, each at its own day's rate. A price or rate is used in place of a missing day for at most 14 days. The chart's line breaks where prices are missing for longer.
- The choice of currency is on the company page. The list shows each share's own currency.
- The careful request code of the SEC reader moved to `sources/web.py`; both readers use it.
- Guarded files changed: `Makefile` and `CLAUDE.md` (what refresh does), `docs/process/gotchas.md`, and `scripts/test_stack.sh`, which now also keeps the tests away from Yahoo.
- No new dependency.

**Tried on 228 real tickers** (30 December 2026: 150 US, 78 Tel Aviv), which gave 148 and 73 histories; Yahoo has nothing under the other seven. 35 had splits or spin-offs, and none shows as a jump. Four Tel Aviv shares jumped 100 times inside their history, which the rule above now catches. Closed days repeated the old price. Two shares taken off the market answered with one day.
**Compared**
- Nine companies listed in both places: the Tel Aviv price in dollars against New York's, about 973 days each. The middle ratio is 1.000 to 1.003, the extremes 0.89 and 1.22. No unit error on any day. Both sides are from Yahoo.
- Bezeq with other public pages: Investing.com gives 724.2, 723.7 and 743.0 agorot for 20 and 15 October and 24 September 2026, Google Finance 780.00 for 1 June. The app has 7.242, 7.237, 7.43 and 7.80 shekels.

**Not done, or not verified**
- A wrong unit that is the same in the whole first answer cannot be seen by code. It would show as a price 100 times off.
- The dollar rate and US prices were not compared with a second source. The Bank of Israel's page was not tried.
- Yahoo may change or stop at any time. Not run on a Mac.
