# ADR-006: The most a call can cost is set aside before it is made

Status: Accepted · 30 December 2026

## Context
The owner's budget is 7 USD a month for running and 3 for testing, with a hard stop. What a call costs is known only after it, from the answer's token counts. Several calls can go at once, an answer can get lost after it was paid for, and the app can stop in the middle. Counting a question's tokens is free, and an estimate. Prices: `apps/api/floor/llm/prices.py`, with the date they were checked.

## Decision
- `Asker.ask` in `floor/llm` is the only way to a model. No function hands out a model that skips it. A test reads the imports of all code and fails when any goes around it, by the SDK, by our own reader of it or by another package (`tests/ways_to_a_model.py`).
- Each call is a row in `ai_calls`, written **before** the call at its highest possible cost: the counted question, 2% more, and all of `max_tokens`. From 90% of the length where a model gets dearer, the higher price is reserved. The row's cost is what counts toward the limits.
- Checking the limits and writing the row is one step under one lock of the database, for every process. So calls at once cannot pass a limit together.
- After the answer, the real cost takes the place of the highest one. **When the real cost is not known, the highest stays:** a time-out, a lost connection, an error of 500 or more, an app that stopped, and any error that the next point does not name.
- The errors 400, 401, 402, 403, 404, 413 and 429 count as nothing: they are given before a model starts. An answer that is refused, cut off or of the wrong form costs what its token counts say.
- The SDK never tries again by itself, and follows no redirect. Whoever wants a second try asks again, and it is reserved again.
- Three limits: the month for running, the month for testing, and one run of either. Months are calendar months in UTC, as in the Claude Console. A call belongs to the month in which it left.
- A model that is not in the price table is not asked. We use nothing that has another price: no cache, no tools of Anthropic's, no fast mode, no choice of region.
- The key is only in `.env` on the owner's computer and reaches only the API. Errors of the SDK are not passed on or logged, only their kind.

## Consequences
Good: the limit holds even when things go wrong, and the ledger is never below the bill for any reason we know.
Bad: the ledger can be above the bill, so runs can stop a little early, most of all after a series of faults at Anthropic. A large `max_tokens` reserves much, so agents must choose it with care.
Bad: the ledger is in this computer's database. A wiped database forgets the month. The second stop is the monthly limit of the workspace in the Console, and the third is prepaid credit without automatic reload.
Bad: a price that changes makes the ledger wrong until the table is changed.

## Alternatives
- **Only the Console's limit.** It stops everything at once, knows no runs and cannot tell running from testing.
- **Adding up the costs after each call.** Several calls at once, or one large one, can pass the limit.
- **Asking Anthropic for the cost.** Needs a key with rights over the whole account.

## Revisit when
The Console's bill for a month is higher than the ledger, or runs stop early although the Console shows room.
