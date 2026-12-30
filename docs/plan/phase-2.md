# Phase 2: facts, rules and costs behind the plan

Approved by the owner on 30 December 2026. The tasks are T006 to T010 in `tasks/`, all full track, one after the other.

## Facts checked in the documentation (30 December 2026)

| Fact | Source |
|---|---|
| Haiku 5.5 `claude-haiku-5-5`: 0.10 in / 0.50 out USD per million tokens up to 100,000 prompt tokens. Over that, the whole request costs 0.50 / 2.50 | platform.claude.com/docs/en/about-claude/pricing |
| Sonnet 5.6 `claude-sonnet-5-6`: 2 / 10. Opus 5.6 `claude-opus-5-6`: 4 / 20 (not used in this phase) | the same |
| Thinking is on by default on both, is billed as output and counts toward `max_tokens`. Sonnet 5.6 cannot turn it off. Default effort is `medium` | platform.claude.com/docs/en/models/overview |
| Structured output works on both, but not together with the API's citations (error 400). So our own passage numbers carry the sources | .../build-with-claude/structured-outputs |
| Check the stop reason before parsing: `refusal`, `max_tokens`, `schema_enforcement_failed` (may be billed). String lengths are not enforced | the same |
| Counting tokens is free, and an estimate | .../build-with-claude/token-counting |
| A workspace can have its own monthly spend limit. Reached: error 400, "You have reached your specified workspace API usage limits" | .../manage-claude/workspaces, .../api/rate-limits |
| No free credit. The smallest purchase is 5 USD | .../about-claude/pricing |
| Versions on PyPI: `anthropic` 2.25.0, `langgraph` 1.3.6, `langgraph-checkpoint-postgres` 3.3.1 | pypi.org |
| `langgraph` brings in `langchain-core` | pypi.org |

## Rules for every task here

- Tests replay recorded answers or use the fake. The tests' copy of the app never gets a key.
- Paid runs happen only on the owner's Mac, where the key is, with an allow from the owner. The key never goes to GitHub, a cloud session or a chat.
- Report text is data. It goes to the model as marked passages, and agents in this phase have no tools at all.
- Evaluation cases use public reports of example companies, never the private list.
- Each paid test run is written into the task's `spend`.

## The cost estimate, and what it rests on

**Not measured.** The SEC refused to show full reports to a cloud machine without a contact address, so report sizes are assumed. T007 measures them.

| One company file | Haiku, tokens in / out | Sonnet, tokens in / out | Cost, USD |
|---|---|---|---|
| Passes the first time | 170,000 / 20,000, in pieces under 100,000 | 30,000 / 8,000 | 0.17 |
| With its one revision | 190,000 / 25,000 | 65,000 / 14,000 | 0.30 |
| A report twice as long, with a revision | 340,000 / 40,000 | 120,000 / 20,000 | 0.49 |

Output includes thinking. One run is stopped at 0.50.
