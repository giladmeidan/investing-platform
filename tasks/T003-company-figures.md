---
id: T003
title: Read five years of figures, each linked to its report
phase: 1
track: full
depends: T002
status: review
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

## Build log
Built in the project thread itself, as T001 and T002 were. Reviewer and verifier are separate.

**How a figure is chosen** (`apps/api/floor/sources/sec_answers.py`)
- Each report's own statement is taken, then the latest report wins. An unchanged value links to the first report that gave it, so a year links to its own report.
- Names of sales are joined only when they never disagreed inside one report. Otherwise the lesser one may be a part, and the figure is missing instead.
- Only annual reports give years and only quarterly ones give quarters, by the length of the period. So there is no fourth quarter.
- Year names come from the reports about those years, by majority.
- A name counts only if it means the whole. Banks and some others have no operating profit or sales here, and it says "not reported".

**Other choices**
- One reading is stored in one transaction. An answer that lost its newest year is refused.
- `figures_one_current`: the database refuses two current figures for one period.
- Another `sec_id` for a ticker starts anew, so one company's figures never show under another's name. The page also shows the SEC's own name for the company.
- No new dependency: the SEC is read with Python's own library.
- The fake reads files with the same rules. The tests' copy of the app uses it and gets no contact address.
- The API refuses a change that a web page asks for, because this is its first address that changes something.
- Forms 8-K and 6-K are not used: they can hold early figures.

**Tried on 26 real companies** (large US ones, banks, retailers with 52-week years, foreign issuers), from the SEC's data on 30 December 2026. That found, and fixed: a part of a quarter's sales shown as the whole, rounding shown as a correction, and a further name for sales.

**Compared with the reports themselves** (30 December 2026). The page's links were opened: each is the right company's report for the right year. The statement pages in the same report (`R3.htm`, `R4.htm`, `R7.htm`, `R8.htm`) were read with a web reading tool, partly from its stored copies. All four figures of all three years in each report match the app, 36 of 36:

| Report | Year | Sales | Operating profit | Net profit | Operating cash flow |
|---|---|---|---|---|---|
| Apple 10-K, USD millions | 2025 | 416,161 | 133,050 | 112,010 | 111,482 |
| Coca-Cola 10-K, USD millions | 2025 | 47,941 | 13,762 | 13,107 | 7,408 |
| Tower 20-F, USD thousands | 2025 | 1,566,104 | 194,172 | 220,470 | 395,482 |

Quarters, and the years before 2023, were not compared by hand.

**Not done, or not verified**
- Never read the SEC with a real contact address: there is none yet. The reader was tried against a small local server, and its answers came from the SEC with a general name.
- Not run on a Mac.

## Review

## Verification

## Outcome
