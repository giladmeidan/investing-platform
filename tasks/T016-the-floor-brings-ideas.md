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
- **Budget, corrected by the reader:** the 5 USD stop holds, and "two a week" is a most and not a promise. All that runs counts towards the 5, so a busy month ends the search around the 18th to 20th. The search alone: a real card with one revision cost 0.39 USD (T014), so two a week are about 3.40 in an average month and 3.90 in one with five Saturdays, and the choices about 0.15. With the other uses of the plan (3.20 to 3.90) that is more than 5, so the stop cuts the search and leaves files, notes and Ask their 2 USD.
- **Seen while building, fixed:** quarters compared by their place in the list set Q3 beside Q2 of the year before, because fourth quarters are not in it. Now by the last day.
- **Accepted:** a stop of the app between the scout's answer and storing it pays about 2 cents again (`LATER.md`).
- **After the verification,** its two small findings were fixed: unread is said beside an open idea and every other reason, and a choice that left the list says so.
- **Not done:** the two baselines of the scout (AC5). They need the real model on the owner's Mac, so `test_scout_evals.py` fails until then.

- **Findings of the separate reader (31 Dec), before anything was paid:** the figures now stand beside a price that moved alone; the sentence about years of profit names its year and says when that profit is old; a company without reports has its news once and no longer every Saturday; an idea is not begun once its week is over. Tried on the test database.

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
By `verifier`, 31 December 2026, on e20ad5f. Throw-away copies (`scripts/test_stack.sh`): invented model, prices and news, SEC samples, example companies; weeks moved by SQL. Database runs used tests of my own, removed afterwards. No paid call. Screens: `/mnt/project-files/screens/T016/verify-1` to `6`.

AC1: met. A quiet week makes no call and says so (KO off the list, everything read 30 days old).
$ automatic on, then `GET /scout` and `select count(*) from ai_calls`
ai_calls before/after: 29 29 · scout|-|done|scout_quiet · weekly quiet cost 0
screen: "Nothing new at any company, so no AI was asked." (laptop and 390 px)
With the SEC samples gone: "Nothing new at the companies that could be read", and each unread company is named.

AC2: met. Never more than two a week.
$ app: two choices, then large news again in the same week
this_week 2 · scout|-|done|scout_used_up · switch off: no run and no call; on again: it chose
$ database, 4 workable companies, all filing and all offered as choices daily for 10 days, a 24-day sleep, the owner's button twice
floor ideas per week: [('2026-06-13', 2), ('2026-06-20', 2), ('2026-07-11', 2), ('2026-07-18', 2)] · all idea runs 10, by the floor 8
after the sleep: one run, "missed 23", two ideas
As designed: a sleep that ends on a Thursday gives 2 ideas then and 2 more on Saturday.

AC3: met. The 5 USD stop holds; files, Ask and the owner's button work after it.
$ database, spent before the run: 4.49 / 4.50 / 4.51 / 5.00
4.49: 1 idea, month 4.4915 · 4.50: scout asked, idea "waits", month 4.5007 · 4.51 and 5.00: no call, stopped True
$ app, 4.60 spent: POST /ask, POST /companies/AAPL/file, POST /companies/AAPL/idea
spent 4.68, stopped True · Ask: state done, outcome partly · AAPL files 1 -> 2 · ideas 2 -> 3
screen: "The search has stopped for this month. It ends at $5.00. ..."

AC4: met. Code throws away a reason that rests on what is not in the list.
$ database, the played scout answers with: another company's fact; a real id and N999; only an old fact; an unknown ticker; a real fact with "rise by 40 percent"
chosen refused 4 · only NKE chosen, its words dropped (''), its facts shown
The ids and numbers are checked by code; whether the words add something is the fact checker's (Haiku, played here; `test_words_that_do_not_stand_are_not_shown` passed).

AC5: unverified. The 10 obvious and 5 quiet invented weeks need the real model on the owner's Mac. No baseline is stored.

Also seen:
- Open and rejected ideas: AAPL "An idea is open already", TSEM (set rejected by SQL) "The challenger rejected an idea on ..., nothing new since"; no call. 10 chosen tests of `test_scout_database.py` passed.
- Keyboard: a look closes and opens with Tab and Enter. No sideways scroll at 1280 or 390. API stopped: "The app's API is not answering". Empty: "It has not looked yet." A loading state was not observed. Ideas has its line to Floor activity.
- Migration 0018 on a database at 0017 with rows: version 0018, rows kept.
- App killed during a run, then started: the run went on, TSEM chosen and worked out.
- Found (minor): an unread source is not named for a company with an open or rejected idea or no file. With the SEC unreadable, such a week said only "Something was new, but at no company that could be worked out", and TSEM "has published nothing new since", which was not known.
- Found (minor): a company taken off the list while its choice waits: the step ends `dropped`, the look keeps "Not worked out yet." and it still counts as 1 of 2.
- CI `verify` on e20ad5f: **failed** at `test`, 1517 passed, 2 failed (`test_scout_evals.py`, no baseline). The stages after `test` did not run there.

Definition of done, not met: every criterion (AC5) · `verify` green · AI change: evaluation against a baseline · Outcome is empty. Loading state: unverified.

## Outcome
Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
