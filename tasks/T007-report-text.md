---
id: T007
title: Read a report's main parts inside the app
phase: 2
track: full
depends: T006
status: building
branch: task/T007-report-text
pr: 11
done:
waits:
spend:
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
Written by `builder`, 30 lines at most: what was built, choices, differences from the brief, commands and results, what is not done.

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

## Outcome
Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
