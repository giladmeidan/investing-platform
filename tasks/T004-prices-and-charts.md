---
id: T004
title: See prices and charts for US and Tel Aviv companies
phase: 1
track: full
depends: T003
status: planned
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
