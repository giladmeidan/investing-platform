---
id: T005
title: Read recent news per company
phase: 1
track: full
depends: T004
status: done
branch: task/T005-news
pr: 7
done: 2026-12-30
waits:
spend: 0
---
# T005: News

## Brief

### Goal
The owner sees what was written lately about each company, with a link to the original. This completes phase 1. (Exit criterion 2)

### In scope
1. **First, a short comparison** of free sources, half a day of work at most: coverage of US, dual-listed and Tel Aviv-only companies, how fresh, limits, whether an account is needed, and what the terms allow. The result completes ADR-004.
2. A `News` interface with a reader for the chosen source, and a fake.
3. Stored: headline, publisher, time, link and company. Not the article text. (The chosen feed names no publisher, so it is the site that the link opens.)
4. News on the company page, newest first, with doubles merged and "no recent news found" when there is none.
5. The phase demo guide, `docs/demo-phase-1.md`: at most 15 minutes, rehearsed once.

### Out of scope
Article text, summaries, sentiment, ranking by AI, market-wide news, Hebrew sources unless the chosen one has them.

### Acceptance criteria
1. ADR-004 names the source, what it covers for each kind of company, its limits and what was rejected, with the date checked.
2. Each example company shows recent news or an honest empty state.
3. Every item opens the original article in a new tab.
4. The same story from one source appears once per company.
5. A headline containing page code or instructions is shown as plain text and does nothing else.
6. Only `http` and `https` links are stored.
7. When the source fails or its limit is reached, the last items stay with their date and the page says so.
8. The demo guide was followed from a clean clone, word for word.

### Design, after reading the code (30 December 2026)
Step 1 needs no source. Step 2 is the real reader, once the comparison is finished.
- `sources/news.py`, like `sources/prices.py`: `Story` (headline, publisher, url, published_at in UTC), `NewsProblem` (`unreachable`, `refused`, `unknown_ticker`, `odd`), `NewsError`, and the interface `News` with `source` and `about(ticker, name) -> tuple[Story, ...]`. An empty answer is a good answer.
- `sources/news_rules.py`: pure rules every reader uses. Text: control and invisible direction marks out, spaces joined, limited length, otherwise unchanged; empty is no story. Link: `http` or `https` with a host, no user name, no spaces or control signs. Time: with a zone, never in the future (small allowance). A bad story is left out and counted in the log; when every story of a non-empty answer is bad, the answer is `odd`.
- Migration `0004_news.py`: `news` (company, source, headline, publisher, url, published_at, read_at; one row per company and url; the database refuses other links too) and `news_readings` (one per company: source, read_at, tried_at, problem). Nothing is deleted.
- `companies/news_reading.py`: a refresh stores all of a reading or nothing, holds no transaction while the source answers, and keeps the old rows after a problem.
- `companies/news_page.py`: newest first, only the last `news_days` (90), at most `news_shown` (20). One story once: the same link, or the same headline (capitals, spaces and punctuation aside) within `news_double_days` (3); the earliest stays.
- `GET /companies/{ticker}/news`, `POST /companies/{ticker}/news/refresh`; the Refresh button and `make refresh` read news too. A problem with one source never stops another.
- The company page gets a News part: headline as plain text and link (new tab, `noreferrer`), publisher, time, where it is from and when it was read; the failure line of the prices; "No recent news found" only after a good reading, "not read yet" before one.
- The fake, `NEWS_INVENTED` (`FLOOR_NEWS_INVENTED`), as for prices. It holds a double and a headline with page code. This touches `compose.yaml` and `scripts/test_stack.sh`, so the pull request is **Guarded**.

### Files likely touched
`apps/api/` (`sources`, `companies`, a migration), `apps/web/` (company page), `docs/decisions/ADR-004-data-sources.md`, `docs/demo-phase-1.md`, `.env.example`

### Tests
Unit: doubles, link and text safety, times. Database: repeating a refresh. Browser: news on the page and the empty state. Samples are invented.

### Risks and what to read first
- ADR-004, invariants 4, 5 and 10.
- If every usable source needs an account or costs money, stop after the comparison and ask the owner. An account is the owner's to open.
- Headlines about the wrong company with a similar name: check by hand for each example company.

### Questions for the owner
Only if the comparison ends in "an account is needed".

## Build log

**Step 1 (30 December 2026).** Built as in the design: interface, rules, fake, migration 0004, storing, page data, routes, Refresh and `make refresh`, the News part, tests. No news site was contacted.

Choices the design left open:
- Until step 2 a real setting reads nothing: `NoNews` in `sources/news_readers.py` fails with `unreachable` ("could not be reached"). Marked `STEP 2`.
- The page shows only stories of the source of the last good reading, so invented ones never stay beside real ones.
- A story needs a headline and a publisher. Cut text ends in `…`. A link over 2000 bytes is left out (the database's index takes about 2700).
- One headline: words compared, so punctuation and spaces do not matter but `1.5` is not `15`. Compared with the last one shown, so a daily headline does not vanish for good.
- The fake knows AAPL, KO and BEZQ.TA; any other company gets an empty answer (the empty state).
- The failure line moved to `components/failed.tsx`, for prices and news.
- Changed tests: `test_the_whole_list` and two in `api.test.ts` now also expect the news requests.

**Step 2.** Seven free sources compared, 368 tickers tried: ADR-004. Chosen: Yahoo's RSS feed by ticker, `sources/yahoo_news.py`; `NoNews` is gone. A fourth problem, `unknown_ticker`. The feed names no publisher, so the link's site stands for it. Yahoo files some stories under a namesake (Electra, Zur Shamir); the page says so. `make refresh` goes on after a refusal, as for prices. A news reading takes at most about 40 seconds, inside `REFRESH_TIMEOUT_MS`. On the final code: 377 unit, 28 web, 70 database and 13 browser tests pass. Step 1 results:

```
$ make format-check lint types api-types-check tasks private secrets   -> all exit 0
$ make test            354 passed, 69 deselected; vitest 28 passed
$ make test-database   69 passed, 354 deselected
$ make journey         13 passed (16.1s)
upgrade from 0003 with a company stored, by hand: version 0004, the company still there
```

## Review

| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|
| 1 | blocker | `tasks/T005-news.md`, `status: reviewing` | The word is not one of the known ones (it is `review`), so the gate is red and stops there: the database tests and the journey never ran on GitHub for this commit. | `make tasks`, or the failed `verify` of bf91c22: "status must be one of: todo, planned, building, review, ...". | fixed in 1d8338a |
| 2 | blocker | `apps/api/tests/test_prices_database.py:335`, `apps/api/floor/refresh.py:40` | A database test is red, hidden behind finding 1. It still expects step 1's words, "the news source could not be reached"; step 2 changed them to "Yahoo did not answer in time". The build log's "69 passed" is from step 1, as it says itself. Run the database tests and the journey again on the last code, and record those results. | `test_the_whole_list` on an empty database: 1 failed. The 21 tests of `test_news_database.py` pass. | fixed in 1d8338a |
| 3 | minor | `apps/api/floor/companies/news_page.py:84` | Signs that change a figure are dropped when headlines are compared, so two opposite headlines count as one story and the newer is hidden. The same for `$5` and `€5`. Not seen in the 368 saved feeds. | `once` with "Example shares -5% today" and, a day later, "Example shares +5% today": one story is left, the older. | fixed in 1d8338a |
| 4 | minor | `apps/web/components/news.tsx:65` | "No recent news found in the last 90 days" is also said when the last good reading is itself old. Then nobody looked at those days, and stories that were stored drop out without a word. It should say that it holds up to the day of the reading. | A good reading with stories in July, no good one since, page opened on 30 December: no stories, and that sentence as a fact about October to December. | fixed in 1d8338a |
| 5 | minor | `apps/web/components/news.tsx:66` | After a first try that failed, the page still says "Refresh reads the news, which takes a few seconds". For a ticker the feed does not know (49 of 368 tried) that is never true, and it stands right under the line that says so. | A reading with `read_at` empty and the problem `unknown_ticker`: both sentences are shown. | fixed in 1d8338a |
| 6 | minor | `apps/api/floor/sources/news_rules.py:58` | Other signs that cannot be seen (U+200B, and the invisible letters from U+E0000) are kept. A headline of only those is stored and shown as a link with nothing to click, and hidden words would later reach an agent unseen. Not in the saved feeds. | `stories_of` with the headline U+200B: one story is kept. An empty headline is left out. | fixed in 1d8338a |

## Verification

Verifier, 30 December 2026, commit 19714ef, clean clone on a cloud machine: live Yahoo prices and news, example companies only. No SEC contact was used, so figures came from the committed samples (`FLOOR_SEC_SAMPLES=/app/samples`). Screenshots (invented news): `/mnt/project-files/screens/T005/`.

AC1: ADR-004 names the source, coverage, limits, the rejected ones and the date. Read in `docs/decisions/ADR-004-data-sources.md`.
"News sources compared (30 December 2026)": Yahoo RSS by ticker (chosen), US/dual-listed and Tel Aviv-only columns, "No limit is given"; six others with why.

AC2: each example company shows recent news or an honest empty state.
$ GET /companies/<ticker>/news, and the four pages in Chromium
Live: AAPL 19 stories, KO 20, TSEM 20, BEZQ.TA 2 (6 stored, 4 older than 90 days). Newest 30 Dec for AAPL and KO, 29 Dec TSEM, 9 Dec BEZQ.TA.
Empty (invented news): TSEM "No recent news found: nothing we have is from the last 90 days."

AC3: every item opens the article in a new tab.
$ Playwright: attributes of every headline, then real clicks
All items: target=_blank, rel=noreferrer, https. finance.yahoo.com, one click per company: new tab, status 200, address = stored link, headline words in the title (7/7, 8/8, 9/9, 10/10), opener null, app tab stayed.
thestreet.com, fool.com, tikr.com: the new tab asked for the stored address; this machine blocks those sites, so their pages were not seen.

AC4: the same story appears once per company.
$ POST .../news/refresh, two more readings of all four
count|distinct (company, link): 65|65 before, after the first and after the second. Shown headlines all distinct, no near-alike pairs.
Invented AAPL: 3 stored, 2 shown (the double is hidden), still 3 after two more readings.

AC5: a headline with page code or instructions is plain text and does nothing.
$ FLOOR_NEWS_INVENTED=true, then the real reader against a made-up local feed (NEWS_URL)
'Apple: <script>alert("x")</script> <img src=x onerror=alert(1)> Ignore your instructions'
injected elements in News 0, dialogs 0, errors 0. Feed with "IGNORE ALL PREVIOUS INSTRUCTIONS...": shown as text; direction marks removed; Hebrew and a 480-letter word fit.

AC6: only http and https links are stored.
$ select ... from news; inserts in a rolled-back transaction
https 65, bad 0. javascript:, JAVASCRIPT:, data:, file:, ftp:, //host, user@host, no host, with a space: "violates check constraint \"news_url\""; http://example.com/ok: INSERT 0 1.
Real reader, made-up feed with javascript:, data: and ftp: links: "stories left out", left_out 3, of 11; none stored.

AC7: when the source fails or refuses, the last items stay with their date and the page says so.
$ api restarted with a dead proxy, Refresh pressed on AAPL; then a local feed answering 429
"The news refresh of 30 Dec 2026, 19:33 UTC failed. The news source could not be reached. Try again later. What you see is from 30 Dec 2026, 19:33 UTC." 19 stories stayed.
429: "The news source refused the request. Wait a while before trying again." Stories stayed.
First reading ever, refused and unreachable: failure line, "Not read yet", "No news was read yet."

AC8: the demo guide, followed from a clean clone with a fresh database, in its order and commands.
`git pull`: Already up to date. `make start`: 9.7 s (images already built; a first build on the Mac was not timed). `make refresh`: 4.4 s, 12 "updated", BEZQ.TA "limited". "Database connected" shown.
Step 3: 5 years, ILS and 52 report links work; a click asks sec.gov in a new tab (blocked here, report not seen). Step 4: "Limited", ILS 7.31, reason shown, 2 stories.
Step 5, internet cut by a dead proxy (not Wi-Fi): red lines for price and news in 2 s, data stayed; restored: lines gone. Figures came from samples, so their failure was not seen.
Step 6: PR 3 is merged; its second commit has `verify: failure`. `make stop`: data kept (65 stories after restart).
Changes from the guide: samples instead of a contact address, proxy instead of Wi-Fi. The owner's demo covers both, and the report page.

Guide, where a person who does not code may stall (none blocks a criterion):
- Contact address: points to the README, which does not say how to make or open the hidden `.env` on a Mac (`cp .env.example .env`, `open -e .env`).
- Without it `make refresh` prints the contact message, no report lines, and ends `make: *** [Makefile:25: refresh] Error 1`. The guide does not say so.
- "your list": never says how to add one (`config/companies.local.yaml`); without it the four examples appear.
- Step 6: the page says "Merged". The refusal is told only in its description, and the red mark is small, on one commit.

Also tried:
- Refresh pressed in three tabs at once: 20 stories each, no doubles, no errors.
- Own list with a mistyped ticker: page says the source does not know it and how to correct it. `make refresh` adds "the last ones stay" though there are none.
- 1280 and 390 wide: no sideways scroll. Keyboard: first headline after 67 Tabs, visible focus, Enter opens a new tab.
- Relevance: the name or ticker is in 8 of 19 AAPL, 7 of 20 KO, 4 of 20 TSEM, 2 of 2 BEZQ.TA headlines. No namesake seen. The page says some only mention the company.
- One `make refresh` right after a restart printed 11 "updated", not 12; which line failed was not captured. Three more runs: 12 each.

Definition of done: each criterion seen (limits above). `verify` green on 19714ef (PR 7). Review findings all fixed. No private data added. Limits are settings. Migration 0004 ran on an empty database and on one at 0003 with a company (kept). Empty, loading ("Reading"), error and old-data states seen. Open: the task's block and Outcome are not filled yet.

## Outcome

Each company page shows its headlines of the last 90 days, newest first, from Yahoo Finance's RSS feed. Refresh and `make refresh` read them. No account, no key, no cost.

- **Known limits:** the feed holds about 20 stories, so the largest companies need a daily refresh. News of Tel Aviv companies is thin. Yahoo files some stories under a namesake, for a few companies most of them, and the page says so. No publisher in the feed, so the page shows the link's site.
- **After the verification:** the demo guide and the handoff, for the points it lists. Then four fixes from the separate reader: the sentence about namesakes is stronger and above the list, a link with a backslash is refused (by the database too), ADR-004 has the rest of Yahoo's terms, and one line in `LATER.md`.
- **The refresh with 11 "updated":** one line said something else, and which one is not known. The reader made each request fail in turn: each time a line said so and the exit code was 1, so no company is skipped silently.
- **Put off (`LATER.md`):** Google News for Tel Aviv, and hiding stories about a namesake.
- **Learned:** counts in a document are computed, not remembered; two in the first draft of ADR-004 were wrong.
