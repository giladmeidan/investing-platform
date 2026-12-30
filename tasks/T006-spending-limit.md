---
id: T006
title: Make one AI call, see its cost, and see the limit refuse the next
phase: 2
track: full
depends: T005
status: review
branch: task/T006-spending-limit
pr:
done:
waits:
spend:
---
# T006: The first AI call, and the limit that stops it

## Brief

Approved with the plan of phase 2 on 30 December 2026. Compare it with the code again when the task starts. Rules for every task of the phase: `docs/plan/phase-2.md`.

### Goal
The owner can run `make ai-check`, which makes one tiny real call (under 1 cent), see it on Floor activity with its cost, then set the limit to 0 and see the next call refused.

### In scope
- The `llm` part: the only place that calls a model. An interface, the real one (Anthropic SDK) and a fake.
- Model names and prices in one settings table, with the date they were checked. An unknown model is refused.
- A ledger in PostgreSQL: one row per call with purpose (`run` or `test`), agent, model, tokens, cost, state, time.
- Limits as settings: 7 USD a month for running, 3 for testing, 0.50 for one run or one test run. The month is the calendar month in UTC, as in the Claude Console.
- Floor activity shows the calls, the month's total beside its limit, and whether AI is off.
- Recording and replaying answers for tests, with a missing recording failing the test.
- ADR: how the limit works.

### Out of scope
Agents, LangGraph, changing limits on the screen, streaming.

### Acceptance criteria
1. Before each call the highest possible cost (counted input plus all of `max_tokens`) is reserved in the ledger. If the month or the run would pass its limit, no request leaves the computer.
2. Two calls at once cannot pass the limit together.
3. After the call the real cost, from the answer's own token counts, replaces the reservation. Haiku's higher price over 100,000 prompt tokens is used when it applies.
4. A call whose result is not known (time-out, app stopped) stays counted at its highest cost. The SDK's own retries are off, so that every try is reserved.
5. Without a key the app starts and works as before, and says that AI is off and how to turn it on.
6. The key appears in no log, error, screen, database row or recording. Tested with a planted one.
7. A refusal, a cut-off answer, a schema failure, 401, 429, 500 and the Console's own spend limit each give their own plain message, and what was billed is counted.
8. `make ai-check` for real: the ledger's cost matches the Console's to the cent.
9. Limit at 0: the next call is refused, and the screen says why.

### Risks and what to read first
The ledger lives in this computer's database: a wiped database forgets the month. The Console's 10 USD limit is the second stop. Read ADR-003, invariants 3 and 8, `core/settings.py`, `compose.yaml` (`ANTHROPIC_API_KEY` passed to the API only).

## Build log
Built by the session itself. `floor/llm`: `ask.py` (the only way in), `ledger.py` (the limits), `claude.py` (the only file with the SDK), `prices.py`, `problems.py` (every failure and its sentence), `recordings.py`, `page.py`. Migration 0005 adds `ai_calls` and touches nothing else. `make ai-check`, `make ai-record`. How the limit works and why: ADR-006.

Choices and differences from the brief:
- **AC1, "no request leaves the computer":** counting a question is itself a request, though a free one. So the most the answer alone can cost is reserved first, and without room for it nothing leaves, not even the count. If the room is missing only once the question is counted, that one free count has left, and no paid call.
- 2% and one token are added to the count, because Anthropic calls it an estimate.
- **In `.env` the key is `FLOOR_ANTHROPIC_API_KEY`,** not `ANTHROPIC_API_KEY`. Compose prefers the shell over `.env`, so a key of another project could have been used.
- Errors 400 to 429 count as nothing. Errors of 500 and more, a time-out and a lost connection count at the highest cost, because nothing says that they are free. A refusal counts by its tokens, although some are not billed.
- `inference_geo` is always `global`: a workspace can be set to `us`, which costs 10% more than the price table.
- A call that a limit stopped is a row too, with cost 0, so that the screen can say why.
- No button and no address of the API can start a call. `make ai-check` runs inside the API's container.
- The tests' copy of the app uses an invented model, and `test_stack.sh` empties the key.
- Changed test files that were there: `conftest.py` (removes a key of this computer), `test_compose.py` (one test more).

Not done: the real call, AC8 and the recording of it. They need the owner's key, on their Mac. Until then the replay is tested with an answer written by hand in Anthropic's form.

```
$ make types lint                      -> exit 0
$ pytest -m "not database"             425 passed; vitest 33 passed
$ make test-database                   99 passed
$ make journey                         15 passed (27.1s)
```

## Review
Written by `reviewer`. Replace this text: either the line `No findings.` and what was checked, or the table alone, one row per finding. With `No findings.`, do not use the words blocker, major or minor. Status starts as `open`. The builder writes `fixed`, or `fixed in` and the commit.

| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.

## Outcome
Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
