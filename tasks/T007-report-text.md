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
- An unclear beginning or end means "not found". So does an item under a title of the company's own, and a part that runs past the place of one that was not found.
- A page under 20,000 characters with none of the parts is an odd answer, and the last text stays.
- The limits that decide what a part is (such as 2,000 characters for a reference) are constants beside the rules, not settings: a change of one needs a new edition.
- `floor/core/once.py` replaces `lru_cache` for the three readers. When the first calls came together, each made a reader with its own pace.

After the review and the verification the reader was changed a lot, on real reports. The reviewer saw the first version only, so the second reader should read these files whole.

```
$ make lint types                      -> no issues
$ pytest -m "not database"             680 passed; vitest 38 passed
$ make test-database                   120 passed (at b596b4a; only the reading rules changed after)
$ make journey                         18 passed (the same)
$ damaged sample pages, 40 s each run  no crash in about 35,000
```
The rules added after b7ab95f (parts that run past another item, more ways to hide text) changed nothing in the 237 reports, so only our own tests show that they work. The fixes for the second reader (273cc6a) changed no part's state, beginning or end there either, but they did change tables, see AC8. The last fix (6a3c736, row 24) left all 630 parts as they were: none of these reports has that fault, so only its own test shows the repair.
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
| 16 | major | `report_parts.py`, second reader | The SEC's own titles hold words that were not in the list of title words, so in sentence case and not bold such an item was no mark, and the part before it ran through it. | 10-Q, `Item 1A. Risk factors`, then `Item 2. Unregistered sales of equity securities and use of proceeds`: risks hold both. | fixed |
| 17 | major | `report_parts.py` `holds`, second reader | The same titles in bold without a number were not seen inside a part. | 20-F, bold `Directors, Senior Management and Employees` after item 5. | fixed |
| 18 | major | `report_tables.py` `glued`, second reader | A "$" whose figure is missing took the figure of the next year. | Row `Impair, $, (empty), (empty), 5`: `Impair \| $5` under 2026. | fixed |
| 19 | major | `report_parts.py`, second reader | A plain line with the item's own name began a part again, and what stood before was dropped. | Bold item 1, a plain line of item 8, a plain line of item 1, more text. | fixed |
| 20 | major | `report_parts.py` `with_risks`, second reader | 20-F: a page top `Item 3.D. Risk Factors` won over the bold `D. Risk Factors` before it. | Early pages of the risks are lost. | fixed |
| 21 | minor | `report_page.py` `shape`, second reader | Quadratic, outside the time limit. | A paragraph of 30,000 "\|" at the end of a page: 34 s. | fixed |
| 22 | minor | tables, second reader | A table of one line with an empty cell loses its column; a raised cell of figures reads as a note. | `10<sup>6</sup>` reads as `10 [6]`. | fixed in words: `LATER.md` |
| 23 | major | `report_tables.py` `glued`, `columns_of`, found by reading the 237 reports again after the fix of row 18 | A title with "%" or "$" beside it was made one wide column, so two figures stood in one cell (over 1,000 rows of 96 tables). | Titles `2025, %` over `36,794, 49%`: `36,794 49%`. | fixed in 273cc6a |
| 24 | major | `report_parts.py` `end_of`, second reader | New with the fixes above: a plain line of the contents ended at the bold heading in the body, so a part could begin in the contents. | 10-K with plain contents, and a first heading that is only a bold `Business`: business is `found` with 16 lines of contents. | fixed in 6a3c736 |

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.
AC1 to AC7: commit 81bd8e8, 30 December 2026, cloud machine, images built from it, a throw-away copy (ports 8171/3171, not `make start`): invented samples, own pages, a local fake SEC. No real report was read here. First seen at 3ed3e3c. Screens from then: `/mnt/project-files/screens/T007/`.

AC1: met (432aa6e, reader run directly in Python), with the holes below. Failed at 81bd8e8 and ac39d20: a part ran on over items under titles without a number. The two pages that showed it are now right. Judged on own pages here and on the 237 real reports of AC8.
- fs-title | business: found 30 Businessx30 | risks: found 30 Riskx30 | management: not_found 0
- props (Unresolved Staff Comments + Properties) | risks: not_found 0 | management: found 30
- the same financial statements title as h2, capitals or underline: management: not_found 0
- known limit (`LATER.md`): a title neither numbered nor the item's usual one is not seen
- hole, not in `LATER.md`: the usual title "Properties" alone is not seen, bold or h2 (also "Description of Property"; the title pattern is the stem `PROPERT`): `Properties bold found 61` = 30 risks, the title, 30 paragraphs of shops. It needs a report that leaves only this item unnumbered and has no 1B or 3 heading of this kind before the next number.
- hole, not in `LATER.md`: a usual title in plain or italic text, not bold, is not seen: `fs plain | management: found 61 Viewx30,Financialx1,Figuresx30`
- hole: under 2,000 characters of such items stays in the part: `short swallowed | risks: found 34`
AC2: met on the sample and an own 20-F page. First failed only on the evidence shown here.
- TSEM business found passages 16 sentences 20-34  (heading 'ITEM 4. INFORMATION ON THE COMPANY')
- TSEM risks found passages 19 sentences 1-19    (heading 'D. Risk Factors')
- TSEM management found passages 15 sentences 40-54 (heading 'ITEM 5. OPERATING AND FINANCIAL REVIEW AND PROSPECTS')
- own page: risks found, 'D. Risk Factors', 1-25; business found, Item 4, 26-50; management found, Item 5, 51-70
AC3: met. First failed only on the evidence shown here. Two rival `Item 1A`, a reference to an exhibit, a 10-Q that points to the annual report:
- AAPL risks: not_found 0 heading=''
- AAPL management: elsewhere 1: 'The information required by this item is incorporated by reference to Exhibit 13, our annu'
- KO  risks: elsewhere 1: 'There have been no material changes to the risk factors disclosed in our annual report on '
AC4: met. Links, 24 refreshes at once, then a click in Chromium with the sample served at the SEC's address:
- passage links 121 to the report in the SEC archive 121
- 24 x HTTP 200; 121 rows of report, number, kind, text hash, anchor: same-numbers-and-texts
- link text "15" .../aapl-20270925.htm#i2:~:text=The%20invented%2  -> { hash: '#i2', top: 381, h: 800 }
AC5: met. First failed: a 200 page that is no report replaced the text. Now a newer report answered so, or 403, slow, cut, PDF:
- block | {"problem":"odd"}   | try= odd   newest= 2027-11-03 shown= 2026-11-03 busi 14, risk 21, mana 15
- 403  | {"problem":"refused"} | try= refused shown= 2026-11-03 (slow: unreachable after 6.2s; cut, pdf: odd)
- SEC well again: ok | {"problem":null} | try= None newest= 2027-11-03 shown= 2027-11-03 | asked=1
- screen: "Reading the 10-K filed 3 Nov 2027 failed. [...] What you can read is from before."
By design, a page over 20,000 characters with no part is taken as a report (seen at 26,911, all `not_found`).
AC6: met (432aa6e, reader run directly in Python), within the limits below. Failed at 81bd8e8 and ac39d20: other ways by the text's own style showed hidden text, and a rule lost visible text. Those are fixed, but for the ones listed.
- own style, now left out: opacity:0.001, #ffffff00, #fff0, rgb(100%,100%,100%), translate:-9999px, translateX(-100vw), translateX(-999em), left:-100vw, text-indent:-100em
- hidden but SHOWN: ['opacity:calc(0)', 'clip-path:polygon(0 0,0 0,0 0)', 'rule .a.b', 'rule .a > .b', 'rule .menu .a then .a block']
- `calc()`, `.a.b`, `.a > .b` and what only a browser can see (script, overlaid picture, colour like its ground) are in `LATER.md`; `clip-path:polygon` and the last rule are not named there
- visible: .y > .x grandchild -> seen ; visible: .y p none, #k block -> seen (both lost at ac39d20)
- hole, new at 432aa6e: visible: .sub none, .open .sub block -> LOST (seen at ac39d20). A class's own rule now beats a rule for it inside something. Needs a style block that hides by class and shows again by a longer rule.
- script, `onerror`, `javascript:` link, iframe: [('text', 'A')] ; [('text', 'T <img src=x onerror=alert(9)> js link')] (escaped text of the page, kept as text) ; [('text', 'B')]
AC7: met. First failed after a restart (10 requests in 1 s). Now three restarts of the API, each then 12 first calls at once, fake SEC:
- trial 1: requests 20, smallest gap 0.246 s, most in any 1 s: 5
- trial 2: requests 20, smallest gap 0.230 s, most in any 1 s: 5  (trial 3: 0.244 s, 5)
- user agents {'research-floor reader@floor.example'}
- contact='' and contact='Reader Only': {"problem":"no_contact"}, requests at fake SEC=0

By the builder, after that check: "Properties" and "Description of Property" alone are now seen, and `.open .sub{display:block}` now beats `.sub{display:none}`, each with a test. The other holes are in `LATER.md`.

AC8: met at 273cc6a on every report tried: 0 of 630 parts wrong, 194 of 237 reports with all parts right. That took four rounds of fixes; before them, 5 of 383 parts in unseen reports were wrong. 237 real reports of 237 companies in five sets, read on the owner's Mac. Each unseen set was run once with frozen code, and every part was judged against the page by the session on the Mac, with a script of its own and by eye where they disagreed. Then its faults were fixed.
```
set (first run)      files all right   parts   wrong   missed though it has a heading
A (built with it)    48 of 64
B unseen, 84467a7    48 of 63          163     1       4
C unseen, 153f537    31 of 40          108     3       2
D unseen, 3ed3e3c    29 of 40          112     1       3
E unseen, b7ab95f    26 of 30           82     0       0
all, at 273cc6a      194 of 237 (82%)  630     0       3
```

Tables, at 273cc6a against a6bbd9f, over the same 237 reports (31,414 tables): 324 changed, and no two figures that stood apart share a cell. 382 rows in 206 tables have a "$" with an empty place behind it. In 320 the gap is only layout; in 62 a value is probably missing. 17 of the 62 changed, and all 17 now stand in the right column; one could not be matched to a line; the other 44 are as before, most of them titles, and in 4 of them (one report) an amount still stands one column too far left (`LATER.md`). Figures confirmed under the right year: 23,365 before, 23,515 now.
The last round, on unseen reports, had 0 wrong of 82. A wrong part in a report not tried yet is still possible. By form in E: 10-K 10 of 10, 10-Q 6 of 8, 20-F 10 of 12. The rest are honest misses: mostly 20-F reports whose items stand only in a table of page numbers.
AC9: met. The table with the measured lengths and the corrected costs is in `docs/plan/phase-2.md`: a usual company 0.16 USD, 0.29 with a revision, the longest seen 0.49.

Also tried: Refresh while the SEC stalls (button disabled, then "did not answer in time"); a 1,800-passage risks part (read 1.7 s, page 0.7 s, wide table scrolls inside itself); restart keeps 1800 passages, numbers 301-2100; API stalled shows loading, then the error, then recovers by itself. The bold `Our Business` or `Business` inside item 7, with no Item 1 heading, that made a right management `not_found` at 81bd8e8 is right at ac39d20 (`management: found 27`). `test_report_parts.py` at 432aa6e: 174 passed.
Done-list: CI at 81bd8e8 `verify completed success`; migration 0006 is unchanged since 3ed3e3c, where it ran on an empty database and on one at 0005. At 432aa6e: CI `verify completed success`; AC1 and AC6 met, their holes are in the entries. Minor: the reading rules' thresholds (`ONLY_A_REFERENCE`, `RIVAL`, `MOVED`, `A_REPORT`, `A_SECTION`) are constants, not settings; `/reports/quarterly` with no later 10-Q says "Refresh ... reads it".

## Outcome
A company's latest annual and quarterly report can be read inside the app: the business, the risks and management's view, in numbered passages that open in the original. A part that is not clearly there says so.

- **For T008:** any part can be missing, so the analyst must work without it. The numbers of passages never change inside an edition. Tables are text with `|` between the columns.
- **Costs:** a usual company has half the text that the plan assumed, but the price of a file hardly changes, because Sonnet's writing is most of it.
- **In `LATER.md`:** reports without item headings, one kind of page footer, rarer ways to hide text.
- **Learned:** samples that we make ourselves show almost none of the faults. Each new set of real reports did, until the fifth.
