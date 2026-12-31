# Retro of phase 2

31 December 2026. The owner accepted the phase that day, in the words "phase 2 okay". They did not say whether they ran the demo or had the files written, so neither is counted as shown here. Tasks T006 to T011, pull requests 9 to 16. AI cost of building it: 1.18 USD, on evaluations and real files.

## Exit criteria

| # | Criterion | State |
|---|---|---|
| 1 | Every company that files with the SEC has a file, the others say why not | **Not shown.** Three companies were written in a separate copy (T008, T009). In the owner's app no file was there on 31 December after its update; "Write the files" on Floor activity writes them |
| 2 | Every sentence opens its passage or figure | T008, T009, on the files of the separate copy |
| 3 | No file is called checked unless it was, and the marks are met | T009: 13 of 13 wrong numbers, 51 of 52 other planted mistakes, 1 of 33 true sentences lost |
| 4 | No call can pass the limits, and the spending is shown | T006, and the security pass: 40 calls at once, 9 sent, 31 stopped, inside the limit. The ledger was never compared with the Console |
| 5 | A new report is picked up without the owner, also after sleep, and nothing new costs nothing | **Shown in part.** On a test copy with invented reports. It never slept: its stored times were moved back (T010, Verification). On the owner's Mac the first daily run began by itself, read every company in 24 seconds without a failure, and cost nothing. Not seen there: a run after a real sleep, and a new report |

The security pass found no blocker or major, and four minor points: files that the merge check did not know (below), a slow check and a short-lived package (both in `tasks/LATER.md`), and push protection on GitHub, which is still off and is the owner's setting.

## What went well

- The limit came first, so no later task could spend past it.
- A file costs 6 to 9 cents, against 16 in the plan.
- Real reports and real files found what invented samples did not. Both the reading rules and the questions got better from them.

## What slipped through

Each task had a separate reader, and in each one that reader found something after the review and its fixes.

| Task | Found by the separate reader | Why the review before it missed it |
|---|---|---|
| T006 | A way around the spending limit that its test did not see | The test looked for the ways we had thought of |
| T007 | Six major faults, such as a "$" that took the next year's figure | The review used built pages, the reader more real ones |
| T008 | Five majors in the check by code, such as "a third" without a source | The list of words was checked, not what is missing from it |
| T009 | An old year called the latest | The second try was a path of its own, checked with less |
| T010 | A clock once ahead makes the app pay for one file every day | The review had found the same fault for runs. The fix covered runs, not files |
| T011 | A half year restated alone a year later still passed | The fix covered the cases in the findings |

**Half fixes again.** Phase 1 made the rule "try a fix on another case of the same fault". T010 and T011 still fixed the case and not the whole fault. What helps is to ask where else the same assumption stands: for T010, every place that takes the newest time as the last.

**Two tasks beside each other took the same migration number.** `workflow.md` already says never two with a database change at once. It cost one more round, and no data.

**The first task of phase 3 was merged before the demo of phase 2,** although `workflow.md` says that nothing the demo shows is merged in between. The app on the owner's Mac stayed at the end of phase 2 (5cb9dd9), so the demo there is unchanged.

## What changes

| Change | Where | State |
|---|---|---|
| Files that hold a limit or a protection outside the known folders are Guarded too | `scripts/land_check.py`, with a test | Made with this retro |
| A fix names every other place with the same assumption, and what was done there | `docs/process/workflow.md` | Made with this retro |
| Two tasks with a database change are not built side by side, as the rule already says | The coordinator of the threads | A reminder, no new rule |

## For phase 3

An idea is an argument, not a list of facts, so the weakness of the fact checker matters more there: a true sentence that leaves out what speaks against it. The challenger's planted cases should hold some of these.
