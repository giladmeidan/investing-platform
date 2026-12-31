---
id: T016
title: Find on Saturday what the floor looked at and chose by itself
phase: 3
track: full
depends: T015
status: verifying
branch: task/T016-the-floor-brings-ideas
pr: 24
done:
waits:
spend:
---
# T016: The floor brings ideas

## Brief

Approved with the plan of phase 3 on 31 December 2026. Compare it with the code again when the task starts. Rules, marks and costs for every task of the phase: `docs/plan/phase-3.md`.

### Goal
The owner can open the app on Saturday and find what the floor looked at this week, what it chose and why, without having asked.

### In scope
- After the week's last close (first run of T010 from Saturday on), once a week, made up once if the Mac slept.
- Code first lists what is new for each company: announcements, reports, a price move beyond its usual size, the price against its own past, open ideas. Nothing new anywhere: no AI call.
- The scout (one Sonnet question) ranks at most two companies worth working out, each with its reason, or none. Those go through T014.
- After results or a large announcement, a company may be tried in the middle of the week, inside the same two a week.
- It does not propose a company with an open idea, or one rejected in the last 30 days without news.
- Automatic ideas stop when the month reaches 5 USD (a setting). The screen says so.
- The switch "Automatic runs" of T010 stops this too.
- Floor activity shows what was looked at and passed over.

### Out of scope
Companies that are not on the owner's list, news, any alert.

### Acceptance criteria
1. A quiet week makes no call, and says "nothing new".
2. Never more than two worked-out ideas a week, also after a long sleep and with the owner's button in use. Ideas the owner asks for do not count.
3. The 5 USD stop holds, and files, notes and Ask still work after it.
4. The reasons it gives name facts that are in its list. Code checks this.
5. On 10 invented weeks with a planted obvious choice, it is among the two at least 8 times, and in 5 weeks with nothing worth it, it chooses none at least 4 times.

## Build log
Built on T015's branch (PR 23), by the thread "Let the floor find ideas", 31 December 2026.

- **Built:** `agents/scout` (news, choice, check, page), its step at the end of each daily run, the ideas as steps of their own, migration 0018, `GET /scout`, a section on Floor activity and a line on Ideas. How it works: "How the floor looks for ideas itself" in `docs/architecture/overview.md`.
- **"Beyond its usual size"** is more than 95% of the company's moves over as many days of trading in the year before. **"The price against its own past"** is new when it leaves or enters the range of the years of profit at its last year ends.
- **"Large announcement"** is an 8-K with one of eight item numbers, a report, a 6-K whose first lines say results, or any announcement beside a move beyond the usual size.
- **"At most two" counts choices,** also one that ended in "no idea". A choice is worked out in its own week or given up.
- **The stop** leaves room for a whole idea: the search begins one only while the month's spending plus 0.50 USD is at most 5 USD. So it ends at about 4.50.
- **Budget:** a real card with one revision cost 0.39 USD (T014), so two a week are at most about 3.40 a month, and the choices about 0.15. Inside the 7 USD with files, notes and Ask.
- **Seen while building, fixed:** quarters compared by their place in the list set Q3 beside Q2 of the year before, because fourth quarters are not in it. Now by the last day.
- **Accepted:** a stop of the app between the scout's answer and storing it pays about 2 cents again (`LATER.md`).
- **Not done:** the two baselines of the scout (AC5). They need the real model on the owner's Mac, so `test_scout_evals.py` fails until then.

## Review
| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|
| 1 | blocker | apps/api/floor/agents/scout/work.py:139, news.py:108 | Invariant 6. The look does not know whether anything could be read. When the SEC or Yahoo did not answer, had no contact address or refused, or a price is old (`price_notes` returns nothing), the look is stored as `quiet` and the screen says "Nothing new at any company" and "Nothing new: AAPL". It also uses up the weekly look. | `wire.problem = "unreachable"` on Saturday with results filed that day: four steps failed, and the look is `quiet`, "nothing new at any company, so no AI was asked". Ran it. | fixed in cdfb736 |
| 2 | major | apps/api/floor/daily/plan.py:181, scout/work.py:144 | A company that is chosen and still waits is offered again. When it is chosen twice, `add_ideas` adds two steps for it in one run (`there` is not updated in the loop, and the state is asked per look). It uses both ideas of the week. If the first ends in "no card", the second pays for the whole idea again, up to 0.50 USD. If the first makes an idea, the second says "you had the floor look meanwhile", which is false. | Saturday: AAPL chosen, its idea put off (limit, too many, unreachable). Sunday: the reason is gone and AAPL files results, chosen again. The run has two `idea` steps for AAPL, two rows in `idea_runs`, two analyst questions, `this_week` 2. Ran it with a case that ends in `no_test`, and with one that stands. | fixed in cdfb736 |
| 3 | major | apps/api/floor/agents/scout/news.py:225 | The price move is counted from the close of the day of the last look, or of the last idea. That look, at 04:00 UTC or later that day, only knew the close of the day before. So the move of that day is in no look: too late for the first, already the base of the second. It also hides that the price left its range of years of profit. It happens after each look made up on a weekday and each idea made on one. Saturdays hide it, and so do the tests. | Weekly look made up on Tuesday 16 June, KO falls 10% that same Tuesday. Saturday's look: "did not move from the close of 16 June 2026 to that of 19 June 2026", `quiet`. Ran it. The base must be the last close that was known at that moment. | fixed in cdfb736 |
| 4 | major | apps/api/evals/scout_cases.yaml | The weeks give the answer away and are not what `news.py` writes. (a) `figure_notes` gives each company with an announcement its sales growth and margin. Here none of the six `others` has them, and in 6 of 10 obvious weeks only the right company does. (b) The same six fillers return each week, and the prompt's "Not worth it" list names each of them and each planted quiet company almost word for word (votes, dates of a presentation, a director, the usual dividend, debt that replaces old, papers without content, told again), so the quiet mark tests the list and not judgement. (c) Two "new" facts cannot be new: with the price before the fall, Lindqvist was at 12.4 / 0.774 = 16.0 (range from 16.1) and Zephyrine at 9.8 / 0.865 = 11.3 (range from 15.6), so both were below before and code writes `new="no"`. (d) Negative figures have "-", code writes "−"; some lists have another order than code's. | Compare `others` with `notes_of` (news.py:108), and lines 41 to 46 of prompts.py with the fillers. Fix before the paid baseline: give fillers figures, some of them good, add duller-looking but harmless news that the prompt does not name, and correct (c) and (d). | fixed in cdfb736 |
| 5 | minor | apps/api/floor/agents/scout/news.py:115 | Only the five newest announcements are looked at, also to decide what is large. Results behind five newer ones become "1 more announcement". Foreign companies file many 6-K, and their quarterly results stand only there. | NKE files a 6-K with "Second quarter 2026 results" and then five about shops: "no results and no other large announcement". Ran it. Put the large ones first. | fixed in cdfb736 |
| 6 | minor | apps/api/floor/agents/scout/work.py:93, news.py:104 | A choice between two Saturdays that ended in "no card" leaves no idea, and the weekly look counts only weekly looks. So the same news is offered, chosen and paid for again on Saturday, up to 0.50 USD. The overview says new is what came "since the company's last look". | Wednesday: results, chosen, `no_test`. Saturday, nothing filed since: chosen and worked out again. Ran it. | fixed in cdfb736 |
| 7 | minor | apps/api/floor/agents/scout/news.py:292 | After an annual report the notes give the growth and margin of the third quarter, not of the year just reported: fourth quarters are never in `quarters`, and the first list that has a period wins. | A company with quarters files its 10-K: the notes say "Sales growth was … in Q3". Take the list whose first period ends last. | fixed in cdfb736 |
| 8 | minor | apps/api/floor/agents/scout/page.py:104 | The first idea made any time after a look is shown as "what came of it". A choice that was given up gets the idea of a later choice, or of the owner's button weeks later. `how_it_stands` does the same with a later run. | AAPL chosen in week 1 and given up, chosen and worked out in week 2: the look of week 1 links to the idea of week 2. Read in the code, not run. End it with the look's week. | fixed in cdfb736 |

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.

## Outcome
Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
