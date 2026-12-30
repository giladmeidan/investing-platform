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
- Errors 400, 401, 402, 403, 404, 413 and 429 count as nothing. Every other error, a time-out and a lost connection count at the highest cost, because nothing says that they are free. A refusal counts by its tokens, although some are not billed.
- `inference_geo` is always `global`: a workspace can be set to `us`, which costs 10% more than the price table.
- A call that a limit stopped is a row too, with cost 0, so that the screen can say why.
- No button and no address of the API can start a call. `make ai-check` runs inside the API's container.
- The tests' copy of the app uses an invented model, and `test_stack.sh` empties the key.
- Changed test files that were there: `conftest.py` (removes a key of this computer), `test_compose.py` (one test more).

After the review: with the lock taken out, the new test of calls at once fails, and with it six rounds end well. Finding 6 is fixed in words: the invented model's calls still count, so that the limits can be tried without a key.

Not done: the real call, AC8 and the recording of it. They need the owner's key, on their Mac. Until then the replay is tested with an answer written by hand in Anthropic's form.

```
$ make types lint                      -> exit 0
$ pytest -m "not database"             434 passed; vitest 34 passed
$ make test-database                   102 passed
$ make journey                         15 passed (29.1s)
```

## Review
| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|
| 1 | major | `apps/api/tests/test_llm_database.py:155` | AC2 has no test that fails when it breaks. With 100 tokens in and 1000 out, the first reservation is almost the whole cost, so the second check hides the race. The lock itself is right; nothing guards it. | Replace the `pg_advisory_xact_lock` line in `ledger.py` by `pass`: all 29 database tests pass, this one 8 times of 8. With `counted=50_000`, open connections and room for three, the same code without the lock paid for up to 6 calls (0.0336 of 0.0168 USD, over the limit in 4 of 5 tries); with the lock always 3. | fixed |
| 2 | major | `apps/api/floor/llm/ledger.py:106` | A call that begins before midnight UTC on the last day and is counted after it is checked against the new month, but its row keeps the old `asked_at`. So the old month passes its limit, and the new month never sees a call that left in it. At most one run's limit for each such run. | Month limit 0.0100. A call of 0.00917 on 31 December. Then one with the clock at 23:59:59 for `begin` and 00:00:01 for `raise_to`, counted 90,000: it is paid, December stands at 0.01885. A third in January of 0.00968 is also paid, so 0.01936 left in January against 0.0100. | fixed |
| 3 | major | `apps/api/floor/llm/claude.py:115` | A 408 (time-out) and a 499 (closed) are booked as free, with "Anthropic did not accept the request. This is a mistake in the app." AC4 keeps a time-out at its highest cost. Anthropic's error page says `timeout_error` also comes with other status codes than 504, and does not say these are free, so "400 to 499 costs nothing" in ADR-006 is a guess in the cheap direction. The build log says 400 to 429. | `failure(408, "timeout_error", "The request timed out")` as the answer: the row is `failed`, cost 0, `bad_request`. | fixed |
| 4 | major | `Makefile:32` | `make ai-record` cannot work in a clone: the folder `apps/api/tests/recordings` does not exist, so the shell stops before the call. Nothing is paid. No test runs `ai_check.main` (`--record`, or no key), and no test reads the recording, although CLAUDE.md says that the tests replay it. | `sh -c 'true > apps/api/tests/recordings/ai-check.json.new'`: "Directory nonexistent". | fixed |
| 5 | minor | `apps/api/floor/llm/ask.py:65` | Near Haiku's price step the 2% is not enough: if the count is a little more too low, the call costs five times what was set aside, and can pass a limit. Reserve at the higher price from some way below 100,000. | Counted 98,000, billed 100,500 in and 1000 out: 0.0105 set aside, 0.05275 real. | fixed |
| 6 | minor | `apps/api/floor/llm/invented.py:1` | "It costs nothing", but its calls get a real price and count in the month. After `FLOOR_AI_INVENTED=true` on the owner's app (offered in `gotchas.md`) the month's total holds money that was never spent, and no longer matches the Console. | `Settings(ai_invented=True)` and one `ask`: the row costs 0.0000106. | fixed |
| 7 | minor | `apps/web/lib/spending.ts:7` | The month's total is rounded up to the limit: 6.999 of 7 shows "$7.00 of $7.00" without "Used up", and 6.996 the same. | `dollars("6.999")`; the test at `activity.test.tsx` expects it. | fixed |
| 8 | minor | `docs/decisions/ADR-006-spending-limit.md` | "Nothing else imports the SDK" is true today and guarded by nothing. The limit rests on it, and T007 to T010 add callers. | Add `import anthropic` to `floor/companies`: no check fails. | fixed |

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.

## Outcome
Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
