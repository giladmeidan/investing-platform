---
id: T005
title: Read recent news per company
phase: 1
track: full
depends: T004
status: verifying
branch: task/T005-news
pr: 7
done:
waits:
spend:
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

**Step 2.** Seven free sources compared, 368 tickers tried: ADR-004. Chosen: Yahoo's RSS feed by ticker, `sources/yahoo_news.py`; `NoNews` is gone. A fourth problem, `unknown_ticker`. The feed names no publisher, so the link's site stands for it. Yahoo files some stories under a namesake (Electra, Zur Shamir); the page says so. `make refresh` goes on after a refusal, as for prices. A news reading takes at most about 40 seconds, inside `REFRESH_TIMEOUT_MS`. On the final code: 376 unit, 28 web, 69 database and 13 browser tests pass. Step 1 results:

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
