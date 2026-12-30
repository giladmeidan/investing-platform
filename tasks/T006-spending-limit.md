---
id: T006
title: Make one AI call, see its cost, and see the limit refuse the next
phase: 2
track: full
depends: T005
status: done
branch: task/T006-spending-limit
pr: 10
done: 2026-12-30
waits:
spend: 0.0000285 USD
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

The real call was made on the owner's Mac after the reviews; see AC8.

```
$ make types lint                      -> exit 0
$ pytest -m "not database"             463 passed; vitest 34 passed
$ make test-database                   103 passed
$ make journey                         15 passed (34.1s)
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
| 9 | major | `apps/api/tests/test_llm.py`, second reader | The test that nothing goes around the limit misses `from floor.llm import claude` and `model_of(settings).send(...)`, relative imports and packages such as `langchain_anthropic`. | Add a file with one of them to `floor/companies`: the test passes, and `.send` pays without a row. | fixed |
| 10 | minor | `apps/api/floor/llm/claude.py`, second reader | The SDK follows redirects, so one reservation can cover several requests. | Answer with 307 twice: three requests left. | fixed |
| 11 | minor | `apps/api/floor/llm/ledger.py`, second reader | The time is read before the wait for the lock, so a wait over the month's end dates the call in the old month. | Hold the lock over midnight. | fixed |
| 12 | minor | `apps/api/floor/llm/claude.py`, second reader | The fix of 10 passes `transport=None`, and the SDK then sets no TCP keep-alive. A router may drop a long, silent answer that was paid for. | Compare the socket options of the two clients. | fixed |

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.

Verified 30 December 2026 on the running app (`make start`, separate Compose project, ports 3161/8161, removed afterwards). No key and no request to api.anthropic.com. "Imitated" means a small local server in the API container, reached with `docker compose exec -e ANTHROPIC_URL=...`, and a planted invented key that it received and echoed back in its errors. `ai-check` below is `python -m floor.ai_check` in the container. What real Anthropic answers is not shown by any of this.

AC1: met. The highest cost is reserved first; without room nothing leaves.
```
ai-check while the imitated answer waits:   95|open|0.0005511000|          (id|state|cost|input_tokens)
AI_ONE_RUN_USD=0.0004    "The limit for one run leaves no room..."    requests received: 0
AI_TEST_MONTH_USD=0.08   "This month's limit leaves no room..." (0.083026 spent)    requests received: 0
AI_ONE_RUN_USD=0.00052   refused; received only: ok /v1/messages/count_tokens   (the free count, as the build log says)
```
AC2: met. 12 processes started at the same second, each answer 8 s in flight.
```
month, room for 3 (three rounds, each):   3 paid / 9 refused: month_limit
one run id, limit 0.0012, room for 2:     2 paid / 10 refused: run_limit
 answered |  2 | 0.0001160000
 stopped  | 10 | 0.0000000000
```
AC3: met against imitated token counts. Prices compared with a second reading of platform.claude.com/docs/en/about-claude/pricing: Haiku 0.10/0.50, over 100,000 tokens 0.50/2.50; Sonnet 5.6 2/10. They match.
```
95|open|0.0005511000|      ->  95|answered|0.0000580000|480
 16 | answered | 0.0750500000 |  150000 | 20          (the higher price)
cost 100000 0.01001        cost 100001 0.0500505
highest 90000 0.0095       highest 90001 0.0475005
```
AC4: met. Time-out, lost connection, 500 and a killed app stay at the highest cost. One POST per call, so no retry.
```
No answer. The answer did not arrive. The call may have been paid for.    (AI_TIMEOUT_SECONDS=2)
This call: 0.000551 USD (the highest it can have been).
429 /v1/messages/count_tokens, 429 /v1/messages, 500 /v1/messages/count_tokens, 500 /v1/messages
`docker compose kill api` in mid-call, then up:   98 | open | 0.0005511000 |  |
GET /activity (AI_TIMEOUT_SECONDS=5, 16 s later): 'state': 'unknown', 'cost': '0.0005511000', 'highest': True
```
AC5: met. No key: pages /today, /activity, /companies answer 200; `ai_calls` empty.
```
$ make ai-check
AI is off, because there is no key.
Add this line to the file .env, with the key from the Claude Console, then run make start:
  FLOOR_ANTHROPIC_API_KEY=<your key>
screen: AI is off, because there is no key. Everything else works as before. To turn it on, ...
```
AC6: met, with an imitated server. 50 requests carried the planted key; it echoed it in error texts, answer texts and a broken 200. Searched after that, with `LOG_LEVEL=DEBUG` runs and `--record` among them:
```
ai-check output: 0    app log lines at DEBUG: 0    recording output: 0    docker compose logs: 0
pg_dump of the database: 0    GET /activity (API): 0    /activity page: 0    openapi.json: 0
a key with a space: AI is off, because the key in .env has a space or a sign that no key has.
```
AC7: met against imitated answers (the form of each is the SDK's and the code's idea of Anthropic's, not a captured one).
```
refusal   The model refused to answer.                                        0.000058
cut off   The answer was longer than allowed and was cut off, ...             0.000058
schema    The answer did not have the form we asked for, ...                  0.000058
401       Anthropic refused the key. It may be mistyped, expired or ...       0 (nothing paid)
429       Anthropic said that we ask too much at once. ...                    0
500, 529  Anthropic had a fault. The call may have been paid for.             0.000551
Console limit (400 with its words; 429 enforced_spend_limit_reached)
          The spending limit set in the Claude Console is reached.            0
credit    There is no credit left in the Claude Console, or its payment ...   0
```
One gap: a 429 with `contract_spend_limit_reached` (also a type in the SDK) says "ask too much at once. Try again in a few minutes", not that a spend limit is reached. It is for contract customers; cost 0 is right.

AC8: the call was made and worked; its cost was not compared with the Console. The owner was asked to compare the tokens there (230 in, 11 out), gave no numbers, and said on 30 December 2026 that it is OK to continue. So the cost rests on the token counts in Anthropic's own answer and its published prices. On the owner's Mac at 370c29f, 30 December 2026, 21:03 UTC, one paid call, made by the builder's session with `make ai-record`: the same call as `make ai-check`, and it keeps the answer. The recording is `apps/api/tests/recordings/ai-check.json`, and `test_llm.py` replays it.
```
The call worked: Anthropic answered.
This call: 0.000028 USD (230 tokens in, 11 out).
Testing this month: 0.000028 of 3 USD.
1 | test | ai-check | Anthropic | claude-haiku-5-5 | answered | 0.0000285000 | 230 | 11
```
By hand: 230 x 0.10 + 11 x 0.50 = 28.5 millionths of a dollar. The count before the call was 230 too. The key was searched for afterwards in the logs, a dump of the database, the page and the recording: 0 matches. `make start` had replaced the logs from the moment of the call, so those were not searched; the tests and AC6 cover them.

AC9: met, with the invented model (`FLOOR_AI_INVENTED=true`), the limit set as a shell variable that Compose reads like `.env`.
```
FLOOR_AI_TEST_MONTH_USD=3: make ai-check  ->  The call worked: an invented model answered.
FLOOR_AI_TEST_MONTH_USD=0: make start, make ai-check
No answer. This month's limit leaves no room for the call, so it was not made.
 100 | stopped  | 0.0000000000 | month_limit
screen: Testing under $0.01 of $0.00 / The limit is 0, so no call is made. / Not made
```
On the owner's Mac too, with the real key and `FLOOR_AI_TEST_MONTH_USD=0 make start`, then `make ai-check`:
```
No answer. This month's limit leaves no room for the call, so it was not made.
2 | test | ai-check | Anthropic | claude-haiku-5-5 | stopped | 0.0000000000 | month_limit
```

Tried beyond the brief:
- A limit mistyped in `.env` (`0,5` or `-1`): `make start` stops with "Input should be a valid decimal" (or "greater than or equal to 0"), under a Python traceback, then "Not started, and nothing was changed". The app already running stays up with the OLD limit: someone who meant to lower it must read that.
- Calls a month old (dates moved in the throw-away database): both totals show $0.00 of the new month, the calls stay listed with their dates.
- Database stopped: the screen says it "cannot be read, because the database is not answering"; `ai-check` says "Stopped: the database did not take it (OperationalError)." and makes no call.

Screen: 1280 and 390 wide, no sideways scroll. Empty, error, old-data seen. No loading state of its own (no page of the app has one). Six screenshots in `/mnt/project-files/screens/T006/`.

Definition of done: migration 0005 runs on an empty database and from 0004 with another table left in place (seen); every limit is a setting; nothing private added. Open when this was written: "evaluation against the baseline" has nothing to run on yet (no agent prompt).

## Outcome
The app can ask a Claude model, and only through a limit. Before each call the most it can cost is reserved, and without room the paid request is not sent. Floor activity shows each call, both months beside their limits, and why AI is off. One real call on the owner's Mac cost 0.0000285 USD.

- **For T007 to T010:** ask with `asker(engine, settings).ask(run, question)`. `tests/ways_to_a_model.py` fails for any other way.
- **Known limits:** a wiped database forgets the month; the Console's limit is the second stop. A mistyped limit in `.env` stops `make start`, and the app that runs keeps the old limit.
- **After the verification:** four fixes from the separate reader (rows 9 to 12) and the real call.
- **Not checked:** the ledger against the Console (AC8). The owner said to continue without it. It is in `LATER.md`.
- **Learned:** a test for a race must fail when the lock is taken out. The first one did not.
