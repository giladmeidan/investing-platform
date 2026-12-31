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

**The lengths are measured (T007, 30 December 2026)**, on 207 real reports read on the owner's Mac. They count the three parts of an annual report and the two of a quarterly one, not the whole report. Twelve were counted with the free token counter, which gave 3.0 to 3.4 characters per token. The others are worked out with its median, 3.19.

| Tokens in the parts of one report | Smallest | Half are below | 9 of 10 are below | Largest |
|---|---|---|---|---|
| Annual, form 10-K | 16,000 | 62,000 | 109,000 | 186,000 |
| Annual, form 20-F | 19,000 | 65,000 | 121,000 | 241,000 |
| Quarterly, form 10-Q | 3,000 | 21,000 | 49,000 | 87,000 |

Only reports with all parts found are counted. The first three columns come from the first 127, the largest from all. One bank whose management part was not found has about 90,000 tokens in that part alone.

**What it changes:** the plan assumed 170,000 tokens to read for a file. A usual company has about half of that, and the largest pair seen would have about 270,000. The cost hardly moves, because reading with Haiku is cheap and most of the cost is Sonnet's writing. The tokens out, and Sonnet's tokens in, are still assumed: T008 measures them. Pieces under 100,000 are still needed, since a tenth of the annual reports is longer.

| One company file, both reports | Haiku, tokens in / out | Sonnet, tokens in / out | Cost, USD |
|---|---|---|---|
| Usual length, passes the first time | 95,000 / 12,000, in pieces under 100,000 | 30,000 / 8,000 | 0.16 |
| Usual length, with its one revision | 115,000 / 17,000 | 65,000 / 14,000 | 0.29 |
| The longest seen, with a revision | 300,000 / 38,000 | 120,000 / 20,000 | 0.49 |

**Measured (T008, 31 December 2026)**, six files with the second and third version of the questions: 0.04 to 0.07 USD each, in 49 to 106 seconds. The reader's tokens are near the estimate (44,000 to 120,000 in, 9,000 to 15,000 out); Sonnet gets far less than assumed (5,600 to 8,000 in, about 2,000 out), because it sees only the facts. So a file with a revision should stay under 0.15.

**Measured with the fact checker (T009, 31 December 2026)**, four files: 0.06 to 0.09 USD each, in 119 to 180 seconds. The checker asks 21 to 26 questions for about 0.01 in all, and one correction costs 0.007 to 0.015. An evaluation costs 0.07 to 0.08.

Tokens in include passage numbers and instructions, assumed at a tenth. Output includes thinking. One run is stopped at 0.50.
