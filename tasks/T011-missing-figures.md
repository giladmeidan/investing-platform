---
id: T011
title: See the cash flow and operating profit that were missing
phase: 2
track: full
depends: T003
status: done
branch: task/T011-missing-figures
pr: 14
done: 2026-12-31
waits:
spend: 0
---
# T011: The missing company figures

## Brief

The owner chose this on 31 December 2026 as a small addition to phase 2, beside T010. No AI call.

### Goal
The table of quarters has a cash flow for each quarter, and a company that names no operating profit has one, wherever its reports give it beyond doubt.

### In scope
1. Cash flow of a second or third quarter: the months since the start of the year without those up to the quarter before.
2. Operating profit where no report names one: profit before tax without other income and expenses, only when sales without the report's own costs give the same amount.
3. The page marks both as calculated, and opens to the two figures and their reports. A company file's sources do the same.

### Out of scope
Fourth quarters, other names for cash flow (both in `LATER.md`), other missing figures, any change to the questions put to a model.

### Acceptance criteria
1. Second and third quarters have a cash flow when the reports give both parts, with the right value.
2. A part that is missing, or was restated by a later report while the other was not, leaves the quarter "not found".
3. A figure that a report gives itself is never replaced by a calculated one.
4. An operating profit is calculated only with the proof of the costs. With interest or anything else in between it stays "not found".
5. A calculated figure is marked, and both its parts open their reports.
6. The parts are stored like other figures: report, period, currency, reading time. Refreshing twice adds no copies.
7. The migration deletes nothing and changes no row.
8. Tried on many real companies, and some values compared with a second source.

### Risks and what to read first
A wrong figure that looks right. "Data sources" in `docs/process/gotchas.md`; `sec_answers.py`.

### Questions for the owner
None.

## Build log
Built in the project thread, which also wrote the brief after measuring the gap on 152 real companies.

- **Stored:** the parts, as their reports give them: span `to_date`, and measures `profit_before_tax` and `other_income`. The calculated figure itself is not stored: `companies/page.py` works it out each time, as it does growth and margin.
- **When the parts fit** (`of_one_season`): reports of the next year repeat both times and may restate them one after the other. The shorter time must have been given first and in the same season, and a restated longer time needs a shorter one restated in the same season.
- **The proof** (`unnamed_profits`): every cost line of `COSTS` that the report uses is counted, and the sums must be equal to the last digit. Both parts come from one report. If one is also inside another, or a line is missing, the sums differ and nothing is shown. A later report with other values and no proof makes the figure missing.
- `Value.id` became `Value.ids`: a calculated value rests on two stored figures.
- Only the newest quarter's values that a file's writer gets can change, not the questions. The stored evaluation is unaffected: its cases have figures of their own.
- In a company file, the first of the two sources says what they give together (`calculated`). It is worked out from the stored figures, so files need no new column.
- After the update a company shows the new figures from its next refresh on.

**Tried on 152 real companies** (SEC data of 31 December 2026, not kept here).
- Cash flow, last 8 quarters of each: 1,128 of 1,143 have one, 759 of them calculated. Of the 15 others, 9 lack a part in the SEC's data (a report gave only another name, or gave nothing) and 6 were restated on one side only.
- Quarters that companies also give themselves were hidden and calculated: 629 of 640 the same, 10 not found, 1 different by 3 million of 2,807, where the report itself does not add up. The company's own value is shown there.
- Operating profit: 1 company gains it, a large drug maker, in all its years and quarters. For companies that name one, it was hidden and calculated: 35 the same, none different, all others "not found".

**Compared with a second source,** the drug maker's own press releases on its results: 2025, 2024, the third quarters of 2026 and 2025. All 4 operating profits are equal, to the million that the releases use.

## Review
| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|
| 1 | blocker | `apps/api/floor/companies/page.py:223` (`of_one_season`) | Criterion 2 is broken when only the longer time is restated. The next year's report normally repeats the shorter time unchanged, 3 months before the longer one is restated. That is within `ONE_SEASON`, so new nine months less old six months is shown as fact. The test case "only the half year is restated" misses it: its first quarter is not repeated a year later, which real reports do. | `with_cash_flows` with Q1 = 5 (filed 1 May 2025, `stated_until` 1 May 2026) and half year = 1 (restated, filed 1 Aug 2026) gives -4, not "not found". Real, among the 8 quarters shown today: a maker of data centre equipment, Q3 2025. Nine months restated from 1,134.9 to 1,108.9 on 28 Oct 2026, half year 626.2 unchanged since 2025: the page shows 482.7, the first reports give 508.7. Its Q2 2024 too (381.5 against 378.4). | fixed |
| 2 | major | `apps/api/floor/companies/page.py:223` | The other direction of criterion 2: only the shorter time is changed and the longer one is repeated as it was. The rule takes that as proof that both fit. One wrong sign in a later filing's data then gives two figures that are far off. | A coffee chain, SEC data up to 1 Oct 2024: its half year to spring 2023 was 2,360.8, and -2,360.8 in the filing of 30 Apr 2024. Shown: Q2 2023 -3,954.0 and Q3 2023 6,424.5. With the first value: 767.6 and 1,702.9. Both were among the 8 quarters shown then. | fixed |
| 3 | major | `apps/api/floor/companies/page.py:172` (`with_profits`), `apps/api/floor/sources/sec_answers.py:382` (`profit_parts`) | The two parts of an operating profit can come from different reports with different rounding. `is_rounding` accepts the large part as the same figure, and refuses the small one (0.4 of 219 million is over its 1/2000), so that one becomes a new version. The result is an amount no report supports, and the page says "corrected" where nothing was corrected (`gotchas.md`: rounding is no correction). | The drug maker, 2024: 12,680.4 (filed 2025) less -219.0 (filed 2026) = 12,899.4. Both reports give 12,899.0. 2024 and 2023 are marked "corrected", only because of rounding. The build log's "all 4 equal" is true only to the million. | fixed |
| 4 | major | `apps/api/floor/sources/sec_answers.py:433` (`costs_prove`, `allowed`) | Criterion 4: the proof allows a difference of a whole million when sales are a round million, so interest or another item up to that size stands between the two and the figure is still shown. | `read(statement(InterestExpense=1, before_tax=34))` in `test_sec_answers.py`: sales less costs is 40 million, the parts give 39, and both parts are kept. On the 152 companies with `OperatingIncomeLoss` removed, all 52 proofs hold with no allowance at all, so an exact match loses nothing there. | fixed |
| 5 | major | `apps/api/floor/agents/file_page.py:212`, `apps/web/components/company-file.tsx:361` | Scope 3 and criterion 5: a company file's sources do not mark a calculated figure. A sentence with a quarter's cash flow lists two amounts, neither of them the one in the sentence, and no word says that it is calculated or which is taken from which. No test covers a file with such a source (`PARTS`, `to_date`). | `FigureSource` has no field for it, and a search for `to_date` or `calculated` in `apps/web/components` and `test_company_file_database.py` finds nothing. | fixed |
| 6 | major | `apps/api/floor/companies/page.py` (`of_one_season`) | Found by the separate reader. `corrected` does not say when the shorter time was restated. One that was amended in its own season let a half year through that was restated alone a year later, against criterion 2. Not seen in real data. | First quarter 5, then 4 (10 June 2025, repeated 1 May 2026); half year 10, then 1 (1 August 2026). The page shows -3 for the second quarter, not "not found". | fixed |

## Verification
Verifier, 31 December 2026, commit 2b48139, app started with `make start` on the committed samples (Apple, Coca-Cola, Tower). "Changed copy" = a sample edited under /tmp and mounted into the API container, read into a fresh database. Screenshots: `/mnt/project-files/screens/T011/`.

AC1: met, with one safe gap. Second and third quarters have a cash flow with the right value.
$ GET :8100/companies/AAPL and /KO ; each part looked up in the raw sample (start, end, filed date, value)
AAPL parts found ... 12 not found: 0      KO parts found ... 12 not found: 0
Coca-Cola Q3 2026: 4928 = 12471 (9 months, 10-Q 2026-10-28) - 7543 (6 months, 10-Q 2026-07-29)
Gap (AC8 data): a steel maker's Q2 2024 has both parts and shows "not found". A later report gave Q1 rounded (459.653 as 460.0), which counts as newer than the half year (1,944.931).

AC2: met.
$ changed copies of Coca-Cola, then GET /companies/KO
half year 2026 removed:               Q2 2026 and Q3 2026 cash NOT FOUND
only 9 months 2025 restated:          Q3 2025 NOT FOUND
only Q1 2025 restated:                Q2 2025 NOT FOUND (Q1 shows -5102, corrected)
9 and 6 months 2025 both restated:    Q3 2025 = 5113 = 3752 - (-1361), corrected; Q2 2025 NOT FOUND (Q1 not restated)

AC3: met.
$ changed copy of Apple: own Q3 2026 cash flow added (1 million over the difference), own operating profit kept beside parts that give 1,000 more
q Q3 2026 ... cash=34370 prof=35695      (both as given, not marked calculated)

AC4: met.
$ changed copy of Apple without OperatingIncomeLoss, with costs, other income and profit before tax added
12 of 12 periods shown equal the removed reported value, e.g. Q3 2026 35695 = 35795 - 100
$ the same for Coca-Cola with 200 million of interest in between:   all 11 periods prof=NOT FOUND
$ Apple with costs 1 million short of the sum:                      prof=NOT FOUND in every period

AC5: met. One display fault on a phone (below).
$ /companies/KO at 1280 and 390, "calculated" opened by Enter
"4,928 calculated / 9 months to 2 Oct 2026 12,471 / less 6 months to 3 Jul 2026 7,543", two links, each to its own 10-Q; no console errors
$ company file written by the invented model (made to cite the cash flow figure), /companies/KO/file
"Operating cash flow, Q3 2026, is calculated: USD 4,928.0 million is USD 12,471 million less USD 7,543.0 million." with both reports linked
Operating profit the same, on the changed Apple copy: "USD 158,063 million is USD 158,163 million less USD 100.0 million."
The sample links were not opened (www.sec.gov does not answer this machine).
Fault (minor): at 390 wide an opened cell (213 px) is wider than the room beside the fixed label column (190 px), so "less 6 months" is cut to "ss 6 months" or the figures are cut; `quarters-390.png`.

AC6: met.
$ psql: rows, to_date rows, current rows, max id, md5 of values; then `make refresh` twice; the same query
168 | 16 | 168 | 168 | 8c1af5a1...      before
168 | 16 | 168 | 168 | 8c1af5a1...      after
operating_cash_flow | to_date | Q3 2026 | 2026-01-01 | 2026-10-02 | 12471000000 | USD | 2026-12-31 13:17:16+00 | 10-Q | 2026-10-28

AC7: met.
$ database filled by the code of c8ebc56 (version 0009, 152 figures), data dumped, upgraded to 0010, dumped again, `cmp`
6518 rows / 6518 rows   ROWS IDENTICAL   (only the two CHECK constraints are wider)
$ then `make refresh`: before it Apple Q2 and Q3 2026 show cash NOT FOUND, after it 28702 and 34369
old figure rows changed or gone, ignoring read_at: 0; new: 16, all to_date

AC8: met.
$ SEC data of 15 more companies, not in the build log's 152 (grocer, meat, sweets, packaged food, waste, miner, steel, car auctions, drug distributor, drug makers, discount stores, asset manager, cruises), through /tmp/scripts/new.py
cash flow in 112 of 120 quarters, 81 of them calculated; 58 reported quarters hidden and calculated: none differ; no operating profit calculated for any
Without: 6 of a discount store chain (only the "continuing operations" name, already in LATER), 1 each of a miner and the steel maker (above)
Second source, results releases (company sites, newswire, or the 8-K exhibit): all equal
grocer: Q2 and Q3 of 2026 and 2025 (978, 1311, 970, 1539)    waste firm: the same four (1640, 1726, 1592, 1545)
meat producer: Q3 2026 and 2025 (640, 774)                    drug maker: Q3 2026 (5035, release says 5.0 billion)

Also tried: API stopped, the company page says the figures "cannot be read, because the app's API is not answering". Not tried: the loading state.
CI: there was no pull request at this point. The `verify` check on pull request 14 is the evidence (line changed by the building session).

## Outcome
- Second and third quarters have a cash flow, and a company that names no operating profit has one where its own costs prove it. Both are marked "calculated" and open to their two parts.
- Which quarters exist has not changed: there is still no fourth. A calculated value has `calculated_from` with its two parts, and `ids` in place of `id`.
- When only one of the two parts was restated, the quarter stays "not found": 6 of 1,143 quarters tried.
- The verifier's fault on a phone (text cut beside the row names) is fixed after its run, and the browser journey tests it.
- Later: fourth quarters, another name for cash flow, small values that a later report rounds.
- Learned: reports of the next year repeat the shorter time months before they restate the longer one, so "stated close together" proves nothing. The review found it on real companies.
- The owner's app shows the new figures after its update and one refresh.
