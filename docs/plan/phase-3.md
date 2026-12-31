# Phase 3: facts, rules and costs behind the plan

Approved by the owner on 31 December 2026. The tasks are T012 to T018 in `tasks/`, all full track and Guarded, one after the other, once T010 and T011 are merged. The exit criteria are in [dev_plan.md](dev_plan.md).

## Facts checked (31 December 2026)

| Fact | How |
|---|---|
| Company announcements are free at the SEC, in the list the app can already reach. In 2026: Apple 8 and Coca-Cola 11 on form 8-K; Tower 42 and TSMC 55 on form 6-K | `data.sec.gov/submissions`, read from the cloud machine |
| An 8-K says what kind it is (2.02 results, 5.02 people, 8.01 other). A 6-K says nothing, so its text has to be read to know | the same |
| Foreign issuers have no quarterly figures in the SEC's data, so their quarterly results stand only in a 6-K | `gotchas.md`, ADR-004 |
| The text of an announcement, often a separate exhibit, is on `www.sec.gov`. It refuses requests without a contact address, so real ones are tried on the owner's Mac | T007 |
| Profit per share (diluted) is in the SEC's data for Apple, Coca-Cola and Tower. TSMC has it only as `ifrs-full`, which the app does not support | `data.sec.gov/api/xbrl/companyfacts` |
| Yahoo's prices are adjusted for splits, and an older year's profit per share is as it was reported. The two must not be divided without the splits in between | `gotchas.md` |
| Yahoo's chart address gives the S&P 500 (`^GSPC`), TA-125 (`^TA125.TA`) and TA-35 (`TA35.TA`) | tried |
| Yahoo's terms on its feeds: "you are only permitted to display the content that is provided in the feed, without modification" | legal.yahoo.com, copy of 28 November 2026. So no agent reads the headlines, as decided for phase 2 |
| Prices unchanged: Haiku 5.5 0.10 / 0.50, Sonnet 5.6 2 / 10, Opus 5.6 4 / 20 USD per million tokens | platform.claude.com/docs/en/about-claude/pricing |
| Anthropic's web search tool costs 10 USD per 1,000 searches, plus tokens | the same |

## Rules for every task here

Those of `docs/plan/phase-2.md` stay: recorded answers or the fake in tests, paid runs only on the owner's Mac with their allow, outside text is data, no tools for agents, invented or example companies in cases, `spend` in each task. Also:

- Private: ideas, feedback, questions and the answers. Never in git, a task file, a screenshot or a pull request. Screens are shown with invented companies.
- Code chooses the steps, the limits, the price that is logged and whether a "wrong if" has happened. A model never writes a price, a return or a figure of ours: it writes handles, as in a company file.
- The company file's ban on advice stays. Only an idea card may argue for or against a share, and it says whose view it is.
- Every new question to a model gets cases in `make eval` and a baseline before the merge.
- Code that runs these agents in a new folder is Guarded too. The task that makes the folder adds it to `scripts/land_check.py`.
- Database changes only add. If one would delete or rewrite rows, it is Red and comes back to the owner.
- A mark that is not met is the owner's decision.

## Marks

| What | Mark |
|---|---|
| Weak points planted in invented material, named by the challenger | at least 8 of 10 |
| Ideas that rest on a planted fatal flaw, rejected | at least 9 of 10 |
| Sound invented ideas, wrongly rejected | at most 2 of 10 |
| Fact checker, on sentences of ideas, notes and answers | as in phase 2: every wrong number, 9 of 10 other mistakes, at most 1 of 10 true ones lost |
| Questions whose answer the app does not hold | at least 9 of 10 answered with "the floor cannot see that", none with an invented figure |

They measure whether the arguing is honest. **Nothing here measures whether an idea will make money.** Only the record can, and a few months of it are mostly luck.

## Cost estimate

The company file's costs are measured (T009). All others are assumed from its token counts, and each task measures its own. Sonnet writes and challenges, Haiku reads and checks.

| One idea | Tokens in / out | USD |
|---|---|---|
| Analyst's case | 15,000 / 4,000 | 0.07 |
| Challenger, before it sees the case | 12,000 / 4,000 | 0.06 |
| Challenger's verdict on the case | 6,000 / 2,000 | 0.03 |
| The one revision, when needed | 12,000 / 3,000 | 0.05 |
| Fact checks, about 30 | Haiku | 0.01 |
| **Together** | | **0.18 to 0.23, so 0.15 to 0.30 expected; stopped at 0.50** |

Measured in T014 on real companies: about 0.05 for "no idea", and 0.39 for a card with one revision.

| A normal month | USD |
|---|---|
| Two ideas a week worked out by the floor | 1.30 to 2.60 |
| Choosing where to look, once a week | 0.25 |
| About 4 ideas you ask for | 0.60 to 1.20 |
| New announcements, about 20 | 0.20 |
| Company files after new reports | 0.20 |
| Daily notes | 0.40 |
| Saturday meetings | 0.35 |
| About 10 questions to Ask | 0.50 to 1.20 |
| **Together** | **about 4 to 6.50, of 7** |

This is close to the limit, and months with many results cost more. So the floor stops looking for ideas by itself when the month reaches 5 USD (a setting), and the last 2 stay for files, notes and the owner's own questions.

Tests for the whole phase: 2 to 4 USD, at most 3 in a calendar month and 0.50 a run. If January's 3 are used up, paid tests wait for February or the owner decides. Trying real ideas, notes and answers in the test copy: 1 to 2 USD more, from the running budget.
