# Retro of phase 1

30 December 2026. The owner ran the demo that day and accepted the phase. Tasks T001 to T005, pull requests 1 to 7, no AI cost.

## Exit criteria

| # | Criterion | Shown by |
|---|---|---|
| 1 | One command starts the app on the owner's Mac | The owner's first start, and the demo |
| 2 | Every company opens, with figures where it files with the SEC | The first real refresh on the Mac and the demo. Some figures are "not found", see below |
| 3 | Every figure links to its report | T003, AC2, and the demo |
| 4 | Missing and old data is labelled, Tel Aviv prices are in shekels | T003, T004, and the demo |
| 5 | Without the network the app opens with the last data | T002 to T005, and the demo |
| 6 | A failing check stops a merge | Pull request 3, refused by GitHub |

The owner reported the demo as a whole, not step by step. **Not complete:** most quarters after the first have no cash flow, and a few companies name a figure in a way the app does not know (`tasks/LATER.md`). The security pass found no blocker or major.

## What went well

- The gate takes about two minutes, so nobody waited for it.
- No key, company list, idea or copied news reached the repository.
- Undoing the rules one at a time showed that a test failed for each one tried.

## What slipped through

| What | Found by | Why the review before it missed it |
|---|---|---|
| T003: a part of the sales shown as all sales, at four utilities and pipelines | The separate reader, on real companies | The first review had found this fault with a built example. The fix covered that example, not the whole fault, and was marked fixed. The 26 real companies tried had none of these kinds |
| T004: every dollar rate had the wrong date, 0.6% off on average | The separate reader, with a second source | Our checks compared Yahoo with Yahoo |
| T005: a failing database test was not seen | The review | A wrong word in the task file stopped the gate before that test ran |

The two wrong figures looked right, and passed every test and a review. Two things showed them: **real companies of a kind nobody had tried, and a source other than the one being read.** The reviews found other wrong figures, with built examples that 26 real companies had not shown, so both are needed.

**A fix can be half a fix.** Checking it against the example in the finding is not enough. It has to be tried on other cases of the same fault.

There was also luck in it. These tasks got a separate reader only because they happened to change a Guarded file. A task that changes nothing but how a figure is chosen would be merged by the session that built it.

## What changes

| Change | Where | State |
|---|---|---|
| The task files are checked before each commit, so a wrong word cannot hide a failing test | `.pre-commit-config.yaml` | Made |
| A figure, or how a source is read, is tried on real companies the builder did not try, and compared with a second source | `docs/process/testing.md`, `definition_of_done.md`, the `verifier` | Made |
| A fix is tried on another case of the same fault, not only on the example in the finding | `docs/process/workflow.md` | Made |
| The path says who really builds: T001 to T004 were built by the session itself. The reviewer never is the one who built | `docs/process/workflow.md` | Made |
| Code that chooses a figure, reads a source or runs an agent is always read and merged by someone who did not build it | `scripts/land_check.py`, `docs/process/standing-answers.md` | Proposed with the plan of phase 2, because only the owner changes who merges what |

## For phase 2

A model's text fails in the same way: it reads well and is wrong. So the checks on it need planted mistakes and real reports of many kinds, not only a careful look.
