---
id: T007
title: Read a report's main parts inside the app
phase: 2
track: full
depends: T006
status: done
branch: task/T007-report-text
pr: 11
done: 2026-12-30
waits:
spend: 0
---
# T007: The words of a report, not only its figures

## Brief

Approved with the plan of phase 2 on 30 December 2026. Compare it with the code again when the task starts. Rules for every task of the phase: `docs/plan/phase-2.md`.

### Goal
The owner can open a company, choose "Annual report", and read its business, risks and management parts inside the app, each with a link to the original. No AI and no cost.

### In scope
- Reading the newest annual report (10-K or 20-F), and the newest quarterly one (10-Q) if it is later, from the SEC's public archive, through the careful reader in `sources/web.py`.
- Cutting it into its parts, and the parts into numbered passages that never change once stored. A later agent points at these numbers.
- A plain reading page. The report's own page code is never shown as code.
- Migration for reports' parts and passages.

### Out of scope
Tables as data (figures stay from T003), pictures, exhibits, forms 8-K and 6-K, search.

### Acceptance criteria
1. For a 10-K: business, risk factors and management's discussion are found, begin and end in the right place, and are not the table of contents.
2. For a 20-F the matching items are found under their own numbers.
3. A part that is not found, or is only a reference to another document, says so. Nothing is guessed.
4. Every passage opens the original report. Reading the same report again changes no passage number.
5. Slow, refused, cut, very large and odd answers keep the last text and say what failed.
6. Hidden text in the page is left out, and script or link tricks do nothing.
7. The SEC's pace and contact rules hold across this reader and the figures reader together.
8. At least 40 real reports of different kinds (bank, utility, drug maker, software, foreign issuer, small company): the share with all parts right is reported, and each failure is one of "not found", never a wrong part.
9. The size of each report in tokens is measured, and the cost estimate of the plan is corrected from it, before T008 makes any paid call.

### Risks and what to read first
The riskiest task that has no AI: report pages have no fixed structure. `www.sec.gov` refused every request without a contact address (403, tried from a cloud machine on 30 December 2026), so real reports are read on the owner's Mac, where the contact already is. Never put a contact in a cloud session, and never look for a way around the refusal. Read `gotchas.md`, "Machine" and "Data sources", and the retro.

## Build log
Built by the session itself. `floor/sources`: `report_page.py` (page to blocks), `report_style.py` (what can be seen), `report_tables.py`, `report_parts.py` (where a part begins and ends), and `sec.py`, which reads the page from `www.sec.gov` at one pace with the figures. `floor/companies`: `text_reading.py`, `text_page.py`. Migration 0006 adds four tables and touches no other. The company page has "Read the reports", and each report a page with its parts.

Choices and differences from the brief:
- No new dependency: the parser is Python's own.
- A stored text is read again only when `RULES` rises. That makes a new edition; the old one keeps its numbers.
- A part is "elsewhere" when its few words only say where the text is. The app does not follow that.
- A raised note number is written [3], because (3) means minus 3 in a report. An empty table cell stays empty, so each value keeps its column.
- An unclear beginning or end means "not found". So does an item under a title of the company's own.
- A page under 20,000 characters with none of the parts is an odd answer, and the last text stays.
- The limits that decide what a part is (such as 2,000 characters for a reference) are constants beside the rules, not settings: a change of one needs a new edition.
- `floor/core/once.py` replaces `lru_cache` for the three readers. When the first calls came together, each made a reader with its own pace.

After the review and the verification the reader was changed a lot, on real reports. The reviewer saw the first version only, so the second reader should read these files whole.

```
$ make lint types                      -> no issues
$ pytest -m "not database"             619 passed; vitest 38 passed
$ make test-database                   120 passed (at b596b4a; only the reading rules changed after)
$ make journey                         18 passed (the same)
$ damaged sample pages, 40 s each run  no crash in about 35,000
```
Not done: no real report was opened in the app itself, only in its reader. That comes with the first `make refresh` on the owner's Mac after the merge.

## Review
| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|
| 1 | blocker | `apps/api/floor/sources/report_page.py:382`, `:478` | An empty cell of a table vanishes, so the figure after it moves under another year. Invariant 6: a missing value takes the next year's value. | Header `(empty), 2026, 2025`, row `Impairment, (empty), 5`: gives `2026 \| 2025` and `Impairment \| 5`. The 5 of 2025 reads as 2026. The same with spacer cells. | fixed in d1f9619 |
| 2 | blocker | `apps/api/floor/sources/report_page.py:308` | A raised footnote number is glued to the figure before it, so a figure is shown that the report does not hold (invariant 2). | `<p>We had 12<sup>2</sup> shops</p>` gives `We had 122 shops`; cell `120<sup>2</sup>` gives `1202`; the same with a span `position:relative;top:-3.15pt`. | fixed in d1f9619 |
| 3 | major | `apps/api/floor/sources/report_parts.py:184`, `:400` | An item line whose title is not in the list is ignored, also in bold. The part before it runs on through that whole item and still says `found`. A wrong part, not `not found` (criteria 1, 3, 8). I3 also lacks `DISCLOSURES ABOUT MARKET`, which 7A has. | 10-K with `<b>Item 1A. Risks Related to Our Business</b>`: business is `found` with 61 passages and holds all 30 risks. 10-Q with `Item 3. Disclosures about Market Risk`: management holds all of item 3. | fixed in d1f9619 |
| 4 | major | `apps/api/floor/sources/report_parts.py:391` | A line that only mentions a later item ends the part, and the rest is dropped without a word. Nothing checks that the next item then comes again. | In item 7, after `<p>See also:</p>`, put `<p>Item 8. Financial Statements and Supplementary Data</p>` and 30 more paragraphs: management is `found`, ends at `See also:`, and the 30 are gone. The same for 1A in business and 7 in risks. | fixed in d1f9619 |
| 5 | major | `apps/api/floor/sources/report_parts.py:223` | The name of an item on top of a page moves its beginning when it is bold: only thin ones are dealt with. The end of business becomes risks. | Business, `<hr><b>Item 1A. Risk Factors</b>`, 4 paragraphs of business, then the real bold heading: the risks begin with those 4, business has lost them, both `found`. | fixed in d1f9619 |
| 6 | major | `apps/api/floor/sources/report_parts.py:359` | 20-F: a small list of sections under item 3 is taken as the beginning of the risks. One lettered line wins although there are two. | Under item 3: `A. Reserved`, `D. Risk factors` as a list, then `A. Reserved` with text, then bold `D. Risk Factors`: the risks begin at `A. Reserved`. | fixed in d1f9619 |
| 7 | major | `apps/api/floor/sources/report_page.py:522` | Each paragraph that is only a number up to 999 is dropped as a page number, wherever it stands. The figure is lost without a word. | `<p>Number of shops:</p><p>45</p>` inside the risks, no page break near: the next passage after `Number of shops:` is the next paragraph. | fixed in d1f9619 |
| 8 | major | `apps/api/floor/sources/report_page.py:508`, `:524` | Short lines near the end of a page are dropped when they repeat, up to 3 blocks away and with their last number ignored. So real subheadings, and different figures, are lost. | Five pages in item 7, each with bold `Net sales` first and `Its margin was 3%.` (4%, 5% ...) last, then `<hr>`: all ten lines are gone, state `found`. | fixed in d1f9619 |
| 9 | major | `apps/api/floor/sources/report_page.py:51`, `:187` | Hidden white text is shown when any box around it has a `bgcolor`, also a white one, or `background-color:rgb(255,255,255)` (criterion 6). Also shown: `color:transparent`, `font-size:1px`, `clip:rect(0,0,0,0)`, `#id{display:none}`. | `<body bgcolor="#FFFFFF"><p style="color:#FFFFFF">HIDDEN</p>` gives the passage `HIDDEN`. | fixed in d1f9619 |
| 10 | major | `apps/api/floor/sources/report_page.py:189`, `:300` | Text that can be seen is dropped where the page has a style block: a rule for print only, both names of `.menu .item`, and white text on a ground that a class makes dark. How many real reports do so is not known. | `<style>@media print{.a{display:none}}</style><p class="a">SEEN</p>` gives nothing. `<style>.d{background-color:#036}</style><div class="d"><p style="color:#fff">SEEN</p></div>` gives nothing. | fixed in d1f9619 |
| 11 | major | `apps/api/floor/sources/report_page.py:59`, `:300`, `:252` | No limit on the time of a reading, and some small pages take minutes. The style rule's expression is quadratic and holds the whole API still: no other request is answered (criterion 5). | `<style>` and 80,000 letters `a` without a brace (0.09 MB): 57 s. 40,000: 12.5 s, and another thread stood still for all of it. 1,990 open `<span>` and 1 million `</b>` (4 MB): over 60 s. `<p>a` 2.5 million times (10 MB): 44 s, 0.8 GB; 60 MB is allowed. | fixed in d1f9619 |
| 12 | minor | `apps/api/floor/sources/report_parts.py:425` | A bold paragraph that ends a part is dropped as if it were the top of the next page. | Business ending with `<p><b>We paid no dividend and will close the Haifa plant.</b></p>`: not among the passages. | fixed in d1f9619 |
| 13 | minor | `apps/api/floor/sources/report_parts.py:434` | A short real text with words like `provided in` is called `elsewhere`, and the page then says the text is not here. | Item 1 of 600 characters: `We make tools. Our products are sold and provided in Israel by three people.` | fixed in d1f9619 |
| 14 | minor | `apps/api/floor/sources/report_page.py:594` | One bad byte makes the whole page be read in the other alphabet; the wrong signs are then stored for good. | A UTF-8 page with one byte `\x92`: `company’s` becomes `companyâ€™s`. | fixed in d1f9619 |
| 15 | minor | `apps/api/floor/sources/report_page.py:130` | `position:relative;top:-3pt`, a raised sign, is taken for a printed line, so notes that begin with one become one passage. | Three `<p><span style="position:relative;top:-3pt">1</span> Note ...</p>` in a row give one passage. | fixed in d1f9619 |

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.
Commit 3ed3e3c, 30 December 2026, cloud machine, a throw-away copy (ports 8171/3171, not `make start`): invented samples, own pages, and a local fake SEC with the tests' placeholder contact. No real report was read here. Screens: `/mnt/project-files/screens/T007/` (1280 and 390: no sideways scroll, no console errors, keyboard reaches the parts).

AC1: met on the samples; a wrong end on one page of my own.
`GET /companies/AAPL/texts/annual?part=` gives business sentences 1-12, risks 20-39, management 50-63, no gaps, no contents or page-number lines, as the page itself. KO 10-Q: management 5-24.
Wrong: Item 1, then a bold `Risk Factors` without a number, 25 paragraphs, `Item 1B`: `business found 51` holds all the risks.
AC2: met on the sample. TSEM 20-F: `business 20-34` (item 4), `risks 1-19` (heading `D. Risk Factors`), `management 40-54` (item 5).
AC3: met. Two rival `Item 1A`: `risks not_found 0`. `incorporated by reference to Exhibit 13`: `management elsewhere 1`. No headings: all `not_found`. Three odder references ("Please turn to the Financial Review ...") give `not_found`, not a guess. The screen says which.
AC4: met. 121 passage links all start with the report's address. In Chromium, with the sample served at that address, clicked links land with the passage in the window (`hash "#i2"`, `top 399` of 800; 20-F by text only).
Read again: same 171 number/text rows, also after 8 refreshes at once and as a new edition; the old edition keeps its numbers.
AC5: not met. A newer report answered 403, 429, 500, 503, 404, slow, trickled, cut (with and without length), over the size limit, gzip bomb, bad or cut gzip, redirect, empty, binary, PDF, dropped: each kept `shown=2026-11-03` with 14/21/15 passages and set `refused`, `unreachable` or `odd`; the screen says so. Other requests answered in under 0.03 s meanwhile.
Fails: status 200 with a whole HTML page that is no report (`<h1>Your Request Originates from an Undeclared Automated Tool</h1>`): `{"problem":null}`, the new filing is stored with all three parts `not_found`, it replaces the old text on the screen, and with the SEC well again `archive requests=0`: never read again.
AC6: not met. Script and link tricks do nothing: `injected elements 0`, `dialogs 0`, every link goes to the report, tags show as text. Sample: no `SECRET` text. On my page 27 of 35 hiding ways are left out; these 8 are shown as passages:
`transform:scale(0)`, `clip-path:inset(100%)`, `color:hsl(0,0%,100%)`, `font:0/0 a`, `display:/**/none`, a `[data-x]{display:none}` rule, an `@media screen{.ms{display:none}}` rule, a closed `<details>`. (Chromium hides them: computed style or `innerText`.)
AC7: not met. Contact: every request to the fake SEC had `research-floor <contact>`; with an empty contact or a name only, `no_contact` and `requests at SEC=0`. Pace, warm app: `gaps 0.25 s`, at most 4-5 in 1 s.
Fails after a restart of the API: refresh and texts/refresh of AAPL, KO, TSEM at once gives `10 requests in 1s`, gaps 0.00-0.04 s (17 requests: 11 in 1 s). Likely cause: `get_company_reports` (`lru_cache`) builds one reader, each with its own pace, per simultaneous first call.
Written by the builder, after the fixes (b7ab95f):
AC5, AC7 now met: 12 first calls at once against a local server: `18 requests, smallest gap 0.25 s, most in 1 s: 5, all with contact: True`; its "Undeclared Automated Tool" page gives `odd: the page is too short for a report`. AC6: six of the eight ways are now left out, each with a test. A closed `<details>` and rules by attribute are not, see `LATER.md`. AC1: a part that holds the title of a part not found is now "not found" too.
AC8: 237 real reports of 237 companies in five sets, read on the owner's Mac. Each unseen set was run once with frozen code, and every part was judged against the page by the session on the Mac, with a script of its own and by eye where they disagreed. Then its faults were fixed.
```
set (first run)      files all right   parts   wrong   missed though it has a heading
A (built with it)    48 of 64
B unseen, 84467a7    48 of 63          163     1       4
C unseen, 153f537    31 of 40          108     3       2
D unseen, 3ed3e3c    29 of 40          112     1       3
E unseen, b7ab95f    26 of 30           82     0       0
all, at b7ab95f      194 of 237 (82%)          0 known
```
So not met to the letter: 5 wrong parts turned up in unseen reports before the last round, and all are fixed. In the last round, 0 of 82. A wrong part in a report not tried yet is still possible. By form in E: 10-K 10 of 10, 10-Q 6 of 8, 20-F 10 of 12. The rest are honest misses: mostly 20-F reports whose items stand only in a table of page numbers.
AC9: met. The table with the measured lengths and the corrected costs is in `docs/plan/phase-2.md`: a usual company 0.16 USD, 0.29 with a revision, the longest seen 0.49.

Also tried: Refresh while the SEC stalls (button disabled, then "did not answer in time"); a 1,800-passage risks part (read 1.7 s, page 0.7 s, wide table scrolls inside itself); restart keeps 1800 passages, numbers 301-2100; API stalled shows loading, then the error, then recovers by itself.
Done-list: CI on PR 11 `SUCCESS`; migration 0006 ran on an empty database and on one at 0005, and drops nothing on upgrade. Open: the majors above. Minor: the reading rules' thresholds (`ONLY_A_REFERENCE`, `RIVAL`, `MOVED`) are constants, not settings; `/reports/quarterly` with no later 10-Q says "Refresh ... reads it".

## Outcome
A company's latest annual and quarterly report can be read inside the app: the business, the risks and management's view, in numbered passages that open in the original. A part that is not clearly there says so.

- **For T008:** any part can be missing, so the analyst must work without it. The numbers of passages never change inside an edition. Tables are text with `|` between the columns.
- **Costs:** a usual company has half the text that the plan assumed, but the price of a file hardly changes, because Sonnet's writing is most of it.
- **In `LATER.md`:** reports without item headings, one kind of page footer, two rare ways to hide text.
- **Learned:** samples that we make ourselves show almost none of the faults. Each new set of real reports did, until the fifth.
