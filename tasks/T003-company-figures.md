---
id: T003
title: Read five years of figures, each linked to its report
phase: 1
track: full
depends: T002
status: planned
branch: task/T003-company-figures
pr:
done:
waits:
spend:
---
# T003: Company figures

## Brief

### Goal
The owner opens a company and sees how it has done over five years, and can check any figure at its source. (Exit criteria 2, 3, 5)

### In scope
1. A `CompanyReports` interface with a reader for the SEC's public data, and a fake.
2. Stored figures: sales, operating profit, net profit, operating cash flow. Each has its period, currency, form, filing date, report link and reading time.
3. Annual figures for the last five financial years, and the last eight quarters where the company files them.
4. Growth and operating margin, calculated in `calculations`.
5. The company page: figures table, one chart, the latest reports with links, "updated at", a refresh button, and `make refresh` for the whole list.
6. "Limited" companies say why there are no figures. A company in an unsupported taxonomy says so.

### Out of scope
Prices, news, the text inside reports, valuation, balance sheet items, scheduled refresh, any AI.

### Acceptance criteria
1. For each example company that files with the SEC, five years of the four figures appear, or the missing ones are marked.
2. Two figures per example company are compared by hand with the report itself. They match, and the link opens that report.
3. A company that changed the name of its sales figure over the years has no gap and no year twice.
4. A financial year that does not end in December has the right label. Quarters are never shown as years.
5. A corrected figure in a later report replaces the older one, and the older one stays stored.
6. A negative, zero or missing base gives "not meaningful" for growth, never a number.
7. When the SEC is slow, refuses, or sends something odd, the page keeps the last figures with their date and says the refresh failed. Nothing half-read is stored.
8. Requests stay under the SEC's current rate limit and carry the contact from `.env`. With no contact set, refresh explains what to add.
9. Refreshing twice adds no copies.

### Files likely touched
`apps/api/` (`sources`, `companies`, `calculations`, a migration), `apps/web/` (company page), `Makefile`, `.env.example`, `docs/process/gotchas.md`

### Tests
Unit: choosing periods and names, corrections, calculations with figures worked out by hand. Database: storing, repeating, a failure half-way. Browser: open a company and follow a source link. Samples: short cuts of real SEC answers.

### Risks and what to read first
- `gotchas.md` "Data sources", ADR-004, invariants 2, 5 and 6. Read the SEC's current access rules first.
- The main risk is a wrong figure that looks right. That is why criterion 2 is done by hand.
- Outside text (company names, form titles) is shown as text, never as page code.
- The owner's contact address must not reach a log, a sample or a pull request.

### Questions for the owner
None. The owner puts a contact address into `.env`.
