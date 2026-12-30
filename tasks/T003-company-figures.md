---
id: T003
title: Read five years of figures, each linked to its report
phase: 1
track: full
depends: T002
status: done
branch: task/T003-company-figures
pr: 5
done: 2026-12-30
waits:
spend: 0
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
- Sales can stand in a report as a total and as sales to customers, which can be equal, smaller or larger (after losses on hedges). The report's own sums decide, such as costs plus operating profit. Without them a total counts when it is not below the other value. When nothing decides, sales are missing.
- A report with only sales to customers counts when that name gave the whole in another report, was never a part, and no larger revenue value stands beside it. If the company never reports anything else, a part could still pass; none was seen.
- Net profit is the shareholders' part. The profit of all owners counts only for a company where the two never differ.
- Only annual reports give years and only quarterly ones give quarters, by the length of the period. So there is no fourth quarter.
- Year names come from the reports about those years, by majority among years with the same last day.
- Growth and margin need two figures that were stated at the same time. After a restatement of only one of them it says "not comparable".
- Banks and some others have no operating profit or sales here, and it says "not found".

**Other choices**
- One reading is stored in one transaction. An answer that lost its newest year is refused.
- `figures_one_current`: the database refuses two current figures for one period.
- Another `sec_id` for a ticker starts anew, so one company's figures never show under another's name. The page also shows the SEC's own name for the company.
- No new dependency: the SEC is read with Python's own library.
- `make refresh` goes through the API, so that one process keeps the pace of all requests.
- The fake reads files with the same rules. The tests' copy of the app uses it and gets no contact address.
- The API refuses a change that a web page asks for, because this is its first address that changes something.
- Forms 8-K and 6-K are not used: they can hold early figures.

**Tried on 26 real companies** (large US ones, banks, retailers with 52-week years, foreign issuers), from the SEC's data on 30 December 2026. That found, and fixed: a part of a quarter's sales shown as the whole, rounding shown as a correction, and a further name for sales.

**Tried again on 152 real companies** after finding 9. 149 give sales. For 5 a year of sales is missing, three of them banks or lenders, because nothing in their reports decides. Sales changed for 13 companies, now the total of their reports' own sums or a total name. Every shown value below another revenue value in the same report was listed and looked at: 13 companies, each with a total that is smaller for a known reason (hedges, sales taxes, rebates). These were checked against the SEC's data, not against the report pages.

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

| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|
| 1 | major | `apps/api/floor/companies/page.py:177` | Growth compares a restated year with a year that no report restated, for example after a part of the business was sold. The result is a real-looking wrong number, not "not meaningful". Quarters and the margin have the same fault when only one side was restated. | Sales 2020: 100, 2021: 110 in their own reports; the report on 2023 restates only 2021, to 95. The page says 2021 fell 5%; the company grew 10%. Seen on a real company: the oldest year shown says sales fell, and its own reports say they grew by more than a tenth. | fixed |
| 2 | major | `apps/api/floor/sources/sec_answers.py:223` | One offset names all years, so a company that moved the end of its year gets wrong names, and quarters follow them. The report's own correct `fy` is overruled. Criterion 4. | Years to 30 June 2019-2022, then calendar years 2023 and 2024, each with the right `fy`: the page names them 2025, 2024, 2022, 2021, 2020 instead of 2024, 2023, 2022, 2021, 2020. From December to June, calendar 2020 is named 2021. | fixed |
| 3 | major | `apps/api/floor/sources/sec_answers.py:270` | A lesser name counts as the whole when no report has both names. No proof is taken as proof, so a part is shown as all sales. The same holds for `ProfitLoss`, which includes minorities. The build log says a name counts only if it means the whole. | Only `RevenueFromContractWithCustomerExcludingAssessedTax` 20 and `RevenuesNetOfInterestExpense` 100 for 2023: sales show 20. Or `Revenues` 110 for 2021, then only the contract name with 30 for 2022: sales show 30, a fall of 73%. Built examples; not seen in the 26 real answers. | fixed |
| 4 | minor | `apps/web/app/companies/[ticker]/page.tsx:287` | "not reported" is said of figures the company did report, under a name the app does not read. It should say that the app did not find it. | A real company's operating cash flow of 2022 is in the SEC's data as `NetCashProvidedByUsedInOperatingActivitiesContinuingOperations`; the page says "not reported". | fixed |
| 5 | minor | `apps/api/floor/sources/sec_answers.py:244` | When a later report gives two values for a year, that report is ignored and the older value stays as current, without a mark. By the file's own rule the figure should be missing. | 2022 is 100 in its own report, then 90 and 91 in the next one: the page shows 100, not marked as corrected. | fixed |
| 6 | minor | `apps/api/floor/sources/sec.py:113` | The time limit is checked only after a read returns, so one request can take twice the limit, and a reading 80 seconds. The web app stops at 60 and shows "This screen failed" instead of the last figures. | A server that sends one byte after 0.9 s and then nothing, with a limit of 1 s: the reader gives up after 1.9 s. | fixed |
| 7 | minor | `apps/api/floor/companies/page.py:101` | A missing year gets an empty column, a missing quarter does not, so a reader can take Q1 and Q3 for neighbours. | Quarterly reports for Q1 and Q3 2023 only: the table shows Q3 2023 beside Q1 2023 and says nothing of Q2. | fixed |
| 8 | minor | `apps/web/app/companies/loading.tsx:7` | It is also the loading state of a company's page, and says "Companies" and "Reading the company list". Found by reading the code, not on a screen. | Open a company while the API is slow. | fixed |

| 9 | major | `apps/api/floor/sources/sec_answers.py` | Found by the separate reader on real companies. Sales to customers were shown as all sales, for two reasons: the total had a name the app did not know, or the total was smaller than the sales to customers and was thrown away as impossible. | `RegulatedAndUnregulatedOperatingRevenue` 110 and sales to customers 100: the page shows 100. `Revenues` 80, sales to customers 100, costs 50, operating profit 30: the page shows 100, not 80. | fixed |
| 10 | major | `apps/api/floor/sources/sec_answers.py` | Found while fixing 9, on two real companies. A later report that repeats only the profit of all owners replaced the shareholders' net profit. | Net profit 60 and all owners' 63 with a minority part of 3; the next report repeats only 63: the page shows 63. | fixed |

## Verification
Run on 30 December 2026 at commit 0640785, on a cloud machine, `make start` with compose project `verify-t003`. GitHub's `verify` check on that commit: success (actions run 52801639931). I did not run `make verify` again.
Sources used: the committed samples, changed copies of them under /tmp, and a small local server standing in for the SEC. Two criteria failed in this run: AC7 for one kind of odd answer, and AC8 with several readers at once. Both were fixed and run again by the building session, marked "After the fix" below. The review's changes came after this run too; "not reported" on the screen is now "not found".

AC1: met. Five years of all four figures for Apple (2022 to 2026), Coca-Cola and Tower (2021 to 2025). Missing quarterly cash flows say "not reported". Bezeq says why it has none. A missing year figure shows "not reported" (seen with a changed copy).
$ FLOOR_SEC_SAMPLES=/app/samples docker compose up -d --wait api; POST /companies/{AAPL,KO,TSEM}/refresh; GET
```
== AAPL figures None 2026-12-30T17:24:10.261330Z Apple Inc.
  years 5
    2026 2025-09-28 2026-09-26 478,834.000 158,063.000 132,175.000 145,097.000 g= 15.1  om= 33.0
    2022 2021-09-26 2022-09-24 394,328.000 119,437.000 99,803.000 122,151.000 g= 7.8  om= 30.3
== KO figures None 2026-12-30T17:24:10.300740Z COCA COLA CO
    2021 2021-01-01 2021-12-31 38,655.000 10,308.000 9,771.000 12,625.000 g= 17.1  om= 26.7
== TSEM figures None 2026-12-30T17:24:10.333740Z TOWER SEMICONDUCTOR LTD
    2021 2021-01-01 2021-12-31 1,508.166 166.511 150.012 421.293 g= 19.2  om= 11.0
  quarters 0
```

AC2: met. Compared with the statement pages of the reports, read with WebFetch (its stored copies). Every value below equals the app's.

| Report (statement page) | Period | Figures on the page |
|---|---|---|
| Apple 10-K 2022 (R3, R8) | FY2022 | 394,328 / 119,437 / 99,803 / cash flow 122,151 |
| Apple 10-K 2026 (R3, R8) | FY2026 | 478,834 / 158,063 / 132,175 / cash flow 145,097 |
| Apple 10-Q 0000320193-25-000057 (R2) | Q2 2025 | 95,359 / 29,589 / 24,780 |
| same page, comparative column | Q2 2024 | 90,753 / 27,900 / 23,636 |
| Coca-Cola 10-K 2021 (R3, R7) | FY2021 | 38,655 / 10,308 / 9,771 / cash flow 12,625 |
| Coca-Cola 10-Q 0000021344-24-000060 (R2) | Q3 2024 | 11,854 / 2,510 / 2,848 |
| Coca-Cola 10-Q 0000021344-25-000029 (R6) | Q1 2025 | cash flow -5,202 |
| Tower 20-F for 2022 (R4, R7), USD thousands | FY2022 | 1,677,614 / 311,674 / 264,569 / cash flow 529,820 |
| same pages | FY2021 | 1,508,166 / 166,511 / 150,012 / cash flow 421,293 |

Links: a click on "394,328" and on "122,151" in the browser opened the address below (the SEC page itself was stubbed, this machine's browser cannot reach www.sec.gov). WebFetch opened that document, Coca-Cola's ko-20211231.htm and Tower's zk2329568.htm: right company, form and year. Quarterly main documents were not opened. curl to www.sec.gov was not used.
```
394,328 opens https://www.sec.gov/Archives/edgar/data/320193/000032019322000108/aapl-20220924.htm title= USD 394,328,000,000, from the 10-K of 28 Oct 2022
```

AC3: met, on changed copies (the samples hold no change of name inside the years shown). Apple's sales under `SalesRevenueNet` for the older periods and the newer name after, both when reports filed before 2024 used the old name and when no period had both: five years, each once, same values.
$ python3 mod.py rename; refresh; select ticker,label,count(*) ... measure='sales' and span='year' and current
```
 AAPL   | 2021  |     1
 AAPL   | 2022  |     1
 AAPL   | 2023  |     1
 AAPL   | 2024  |     1
 AAPL   | 2025  |     1
 AAPL   | 2026  |     1
```

AC4: met. Apple's year ends in September: its years are labelled by that year, and the quarter to 27 December 2025 is "Q1 2026". Years and quarters are in separate tables; every year is about 12 months. No January year-end was tried.
```
    2025 2024-09-29 2025-09-27 416,161.000 133,050.000 112,010.000 111,482.000 g= 6.4  om= 32.0
    Q1 2026 2025-09-28 2025-12-27 143,756.000 50,852.000 42,097.000 53,925.000 g= 15.7  om= 35.4
```

AC5: met. Refreshed, then changed 2025 sales in the 2026 10-K of a copy and refreshed again. The page shows 410,000 with "corrected"; the old value stays.
```
 2025  | 416161000000 | 0000320193-25-000079 | 2025-10-31 | f
 2025  | 410000000000 | 0000320193-26-000026 | 2026-11-03 | t
```

AC6: met. Coca-Cola copy with 2021 sales removed, 2022 zero, 2023 negative. Growth for 2022 (base missing), 2023 (base zero) and 2024 (base negative) is "not meaningful". 2021, which has no sales of its own, says "not reported".
```
Sales	47,941	47,061	−500	0	not reported
Sales growth calculated	1.9%	not meaningful	not meaningful	not meaningful	not reported
```

AC7: met after a fix. With figures stored, each of these left the figures and reports byte for byte the same, kept `read_at`, and recorded the failure:
```
== slow {"problem":"unreachable"} 3.015053s requests=1
== drip {"problem":"unreachable"} 3.010837s requests=1
== 403 {"problem":"refused"} 0.013681s requests=1
== 429 {"problem":"refused"} 0.008017s requests=1
== 500 {"problem":"unreachable"} 0.007828s requests=1
== 404 {"problem":"unknown_company"} 0.008133s requests=1
== garbage {"problem":"odd"} 0.259650s requests=2
== empty {"problem":"odd"} 0.260526s requests=2
== half {"problem":"odd"} 0.259606s requests=2
== cut {"problem":"odd"} 0.260407s requests=2
== gzipbad {"problem":"odd"} 0.008489s requests=1
== redirect {"problem":"odd"} 0.008701s requests=1
== shape {"problem":"odd"} 0.262114s requests=2
== lost {"problem":"odd"} 0.266447s requests=2
```
(timeout set to 3 s). On the screen: "The refresh of 30 Dec 2026, 17:28 UTC failed. The SEC did not answer in time. Try again later. What you see is from 30 Dec 2026, 17:28 UTC."
The case that failed at first: a company name with a NUL character (`"Apple\u0000Inc."`, made up; not seen from the SEC). Nothing was stored, but no failure was recorded, the button led to "This screen failed", and after a reload the page showed the old figures with no sign that the refresh failed. `make refresh` stopped with a traceback (rc=1) at Apple, the first company.
```
{"error":{"code":"unexpected","message":"Something went wrong in the API.","request_id":"b5da45aa0fca"}} HTTP 500
sqlalchemy.exc.DataError: (psycopg.DataError) PostgreSQL text fields cannot contain NUL (0x00) bytes
```
After the fix, the same answer from the local server, with figures stored:
```
$ curl -X POST .../companies/AAPL/refresh   ->  {"problem":"odd"}
$ make refresh
AAPL: the SEC's answer could not be used; the last figures stay
KO: updated
```
And when the API itself does not finish in time (web app's limit set to 1.5 s, the server slow), the page keeps the figures and says: "The refresh did not finish. What you see is what was stored before."

AC8: met after a fix. At first the pace was kept by each program for itself:
One `make refresh` with 20 refreshes through the app: `requests 46 span 9.75s max in any 1s window 9`.
Two terminals each running `make refresh` while the app refreshed (the pace is kept per process):
```
requests 72 max in any 1s window 14 windows over 10: 19
```
After the fix `make refresh` goes through the API, which keeps one pace. Three terminals running `make refresh` three times each, with eight refreshes through the app:
```
requests 70 span 17.25 max in any 1s window 5
```
The SEC's limit is 10 a second. Contact from `.env` (placeholder, sent only to the local server): `UA='research-floor reader@floor.example'`. It appears 0 times in the logs of api, web and db. With none set, no request was sent, and both the page and `make refresh` say what to add:
```
The SEC asks who is reading. Add a line to the file .env, with an email address you are
happy to send to the SEC, then run make start and make refresh:
requests sent: 0
```
Not tried: a request to the real SEC with a contact address, because there is none yet. The owner's first refresh on the Mac will show it.

AC9: met. `make refresh` twice, then six refreshes of Apple at once:
```
 figures | current | reports | readings
     152 |     152 |      58 |        3     (after the first, the second, and the six)
```

**Screens.** Laptop (1280) and narrow (390): no sideways scroll of the page, the tables scroll inside. Seen: never read, loading ("Reading the reports", button off), error over old figures, limited, unknown ticker, database down, API down. Keyboard: menu, Refresh, the table and each figure take focus with a visible outline, and Enter on Refresh reads again.
**Database change.** Empty database: by `make start`. From revision 0001 with a company row: upgraded to 0002, the row stayed.
**Two things the brief did not think of.**
1. Several `make refresh` at once: broke the SEC's limit at first (AC8).
2. `SEC_CONTACT=Floor Reader reader@floor.example` (a name and an address): refused as `no_contact`, and the message says to add the line that is already there. An address alone, with or without quotes, works. After the fix a name and an address work too: `research-floor Floor Reader reader@floor.example`.

**Definition of done, still open:** not run on a Mac.

## Outcome
- A company opens to five years of sales, operating profit, net profit and operating cash flow, with quarters where it files them. Each figure links to its report. Growth and margin are calculated and marked so.
- The Refresh button and `make refresh` read the SEC once `SEC_CONTACT` is set. A failed refresh keeps the last figures and says so.
- `LATER.md`: calculated fourth quarters and quarterly cash flow, and corrections in form 8-K.
- Learned: growth across a restatement looks right and is wrong, so a figure now keeps until when it was still stated. Real companies found faults that invented data had not, and the review's invented data found faults that 26 real companies had not.
- Next: a first refresh on the owner's Mac, then T004.
