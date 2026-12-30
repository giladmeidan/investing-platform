---
id: T005
title: Read recent news per company
phase: 1
track: full
depends: T004
status: planned
branch: task/T005-news
pr:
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
3. Stored: headline, publisher, time, link and company. Not the article text.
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
