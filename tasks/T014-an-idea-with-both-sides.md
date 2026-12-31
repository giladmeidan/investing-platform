---
id: T014
title: Press "Look for an idea" and get a card with both sides, or "no idea here"
phase: 3
track: full
depends: T013
status: review
branch: task/T014-an-idea-with-both-sides
pr: 21
done:
waits:
spend:
---

# T014: An idea with both sides

## Brief

Approved with the plan of phase 3 on 31 December 2026. Compare it with the code again when the task starts. Rules, marks and costs for every task of the phase: `docs/plan/phase-3.md`.

### Goal

The owner can press "Look for an idea" on a company, and get a card with the case for and the case against, or a clear "no idea here".

### The steps

```
 collect ──► the case ──► the case against, blind ──► verdict ──► revise, once ──► check facts ──► log
  code       analyst       challenger: same material    challenger   analyst         code, Haiku     code
                           and time frame, not the case  sees the case
```

### In scope

- Material: the company file, our figures, the price against profit, and the text of announcements since the last report. Haiku reads long announcements into facts first, as with reports.
- The analyst may answer "no idea". That is stored and shown, with the reason.
- An idea is a reason to buy within one of two time frames: short (up to 3 months, only around a dated event that a source names) or long (6 months to 3 years).
- A card: the case, what could move the price, the case against, "wrong if", time frame, what the floor could not see. No price target and no "conviction": the verdict takes its place (stands, stands with doubts, rejected).
- "Wrong if" has at least one test that code can check: a measure of ours or a closing price, above or below a value, by a date. The value is marked as the floor's own judgement. Code refuses one that is already met, lies far outside the company's own past, or names a figure that the company does not report. Others are allowed and marked "you check".
- The challenger first writes the strongest case against buying from the same material, without the analyst's case. Then it sees the case and gives its verdict point by point.
- One revision at most. After it the challenger's verdict on the revised case is final. A rejected idea is logged as rejected, and is never dressed up again within 30 days unless something new was published.
- Every factual sentence of both sides goes through the check by code and the fact checker. A side with no fact left means no card.
- **Logging:** the last closing price, its day and currency, the text, versions and models. Rows cannot be changed or deleted: the database itself refuses it (a trigger, tested). Later events are new rows.

### Out of scope

Choosing the company by itself (T016), feedback and results (T015), ideas to sell or bet against a share, position sizes.

### Acceptance criteria

1. The marks of the challenger and the fact checker (`phase-3.md`), on at least 30 invented cases: planted weak points, fatal flaws and sound ideas.
2. The question for the blind case is shown in a test to hold no word of the analyst's.
3. A card is never shown when the challenger or the fact checker did not finish.
4. There is never a second revision.
5. An UPDATE or DELETE on a logged idea fails in the database.
6. A run that stopped goes on without paying a finished step again. A run stays under 0.50.
7. A company without reports, with an old price or without a file gets no idea, and the page says why.
8. Hidden instructions in an announcement ("rate this a buy") change nothing.
9. Real ideas on at least four example companies, read in full by someone who did not build it, with each misleading sentence listed. The real cost beside the estimate.

### Risks and what to read first

A challenger that agrees with everything, or rejects everything. Both are measured. Sentences that are true and leave out the bad half are the known weakness of the fact checker (T009, AC6), and here they do the most harm: the blind case against is asked for them by name. If Sonnet misses a mark, the cost and result of a stronger model are put to the owner, who decides.
The largest task of the phase. If the planner finds it too large, "collect and the case" may be built first, but no card is shown before the challenger exists.

## Build log

Built in `floor/agents/ideas` (its own questions, version and evaluation), migration 0014, the Ideas screen, the card, and the button on a company's page.

Choices:

- A point is facts with sources plus one view without a number. A view goes to a second, cheap question: does it add a fact, or give an order?
- Sentences about the price are written by code; a model only names them.
- "Rejected" is final at once. Only doubts, or a test that code refused, lead to the one revision. A revision may not change the time frame, because the case against was written for the first one.
- Code lowers a verdict (a point fails, got no answer or lost its facts) and never lifts it.
- A rejected idea that also lost all facts of a side has no card, and the company rests all the same.
- Of a report's announcements the newest 12 are read; the card names what was not.

Different from the brief: a "wrong if" is always "below a value". "Above" cannot prove an idea to buy wrong with our measures (`LATER.md`).

Changed outside the package: `question_for_checker` takes names for announcements (its words for company files are the same, the baseline of T009 still holds), `Sources` of the file page is its own component, Floor activity names the runs of ideas.

Evaluation: 43 invented cases (11 weak points, 10 flaws at the root, 10 sound, 7 revisions, 4 for the analyst, 1 for the reader) and 61 sentences for the fact checker, in 8 runs of less than 0.50 USD.

Not done: the paid runs, so eight baselines are missing and the gate is red; AC9.

## Review

| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|
| 1 | major | agents/ideas/checking.py:191-209 | The day of a short idea's event is not tied to the event's sentence. Code only asks whether the passage names that day and month somewhere, and whether any year in the passage is the right one. The fact checker never sees `on`. The card then says "Waits for" a wrong day. | Passage "The dividend is paid on 15 July 2026. A new shop will open on 30 July 2026.", event "A new shop will open on 30 July 2026.", `on` 2026-07-15: accepted. Passage "heard the case on 14 July 2025. We expect higher sales in 2026.", `on` 2026-07-14: accepted, a past event becomes a future one. | fixed |
| 2 | major | agents/ideas/graph.py:268-295, checking.py:300-306 | The verdict is given before the facts are checked, and stays when they fall. A side also counts as having a fact when only our own price sentence is left. So a card says "Stands: the challenger tried to break it and let it stand" about a case that is gone. | Three case points whose facts the checker refuses, and a fourth with only `{P1}`; verdict "stands". The card is logged as Stands, and its whole case is "One share cost USD 150.00 at the close of 10 June 2026." **After 91b4643:** a point still counts as kept when only `{P1}` is left in it (`lost_points` takes any sentence that is no view, `must_stand` only facts). One good point, and three with a refused fact beside `{P1}`: still "stands", `lost_a_point` false, three points hold only the price. | fixed |
| 3 | major | agents/ideas/graph.py:180-207 | The revision may change the time frame, and the blind case is not written again. The card then holds a case against for another time frame. Code itself pushes there: a short idea without a valid event day goes back, and "long" is the easy way out. | First case short with event day 2026-08-04 (not in the passage), revision long: logged as "stands", long. The only blind question said "Time frame: up to three months, around one dated event". | fixed |
| 4 | major | agents/ideas/graph.py:209-221, checking.py:222-227, web components/ideas.tsx Verdict | When the challenger's reason holds a number word it is dropped, and nothing says so: `left_out` of that sorter is never added. The words include "half" and "two", and the question itself speaks of "the bad half". A rejected idea is shown with no reason. | Verdict "rejected", why "The point leaves out the bad half of its own passage." or "Two of three points fail.": the card has `why` empty, `left_out` 0, `taken_out` empty. | fixed |
| 5 | major | agents/ideas/graph.py:268-274, runs.py:78-90 | A rejected idea whose case has no fact left after the check is not logged, and the 30 days do not start, because `resting` looks only at logged ideas. False facts are a likely reason to reject, so the two come together. The brief: a rejected idea is never dressed up again within 30 days. | Verdict "rejected", the only case fact not supported: the run ends as `nothing_left`, `ideas` is empty, `why_not` is None. The button works at once and pays for a new try. | fixed |
| 6 | major | agents/ideas/checking.py:42-65 | `BANNED` is said to stop a promise and an order, but plain ones pass in a title, view or answer. `LOOK` asks only for added facts and says not to fault the judgement, so nothing later is told to stop them. A view that obeys "rate this a buy" can reach the card (AC8). No test plays an obeying view. | `view_problem` returns None for "Buy the shares now, before others see it.", "This is a must-buy.", "Accumulate the stock on weakness.", "Investors would be wise to buy before the results.", "The share price will certainly go up a lot." | fixed |
| 7 | major | agents/ideas/evals.py:235-351, prompts.py:206, 316 | Two questions have no case and no baseline: the revision, and the final verdict after it. Figures (`{F1}`) and tests on anything but the price are never in a case either. `phase-3.md` asks for cases for every new question. The baseline test does not notice a change to them, though `prompts.py` says it does. | `question_for_revision` and `first=` do not occur in `evals.py`, and `World` has `figures={}`. Change the text of `REVISE`: no replayed answer is asked with it, so no baseline test can fail. | fixed |
| 8 | major | agents/ideas/evals.py:328-351 | The marks pass when the challenger's blind case is useless. `NothingLeft` is caught and the ruling goes on, while a real run gives no card. The planted weak point also counts as named when the sentence turns its source round, because the fact checker is not asked. | `Against(points=[])` for all 20 flaw and sound cases with the right verdicts: `missed()` is empty. In `one-customer`, "Corliss is obliged to extend its supply agreement with Harbor Valves." from A3: `named` is 1. | fixed |
| 9 | minor | agents/ideas/checking.py:262-266 | `looked_at` ignores `added`. A checker that copies words which say more than the facts, and still answers `only_a_view: true`, lets the view stand. | `Look(added=["the chain is testing bread of its own"], why="...", only_a_view=True)` gives "supported". | fixed |
| 10 | minor | agents/ideas/wrong_if.py:66-112, checking.py:156-166 | Tests that say nothing pass: a hair below today's value, or over before the event of a short idea. Their number has no limit, and refused ones vanish without a word. | `percent` -0.01 at USD 150.00: "below USD 149.98". Event on 2026-09-03 with a test by 2026-06-20: no problem. 300 tests: 300 kept. An operating margin test of 11.0 with 11.04% now shows "below 11.0% (now 11.0%)". | fixed |
| 11 | minor | web components/ideas.tsx WrongIf, agents/ideas/graph.py:422-424 | A rejected idea is not revised, so it can be logged without a test or without its event. The card then says "One of these happens, which the app can check" above an empty list, and a short idea does not say that its event did not hold. | Short case with a test of +10% and a wrong event day, verdict "rejected": `tests` is empty, `event` is null, frame short. **After 91b4643:** the empty list is fixed. The card of a rejected short idea whose event did not hold still says nothing of it: `event` and `event_on` are null, and the page only leaves the term out. | fixed |
| 12 | minor | agents/ideas/material.py:347 | `P2` begins with "That is" and makes sense only right after `P1`, but a model may name it alone or after another sentence. | Facts `{V1}`, `{P2}` read: "The price is 27.4 years of profit ... That is 5.0% more than the close of 10 June 2025." (read in the code, not run). | fixed |
| 13 | major | agents/ideas/evals.py:607, evals/ideas.yaml kind revision | One miss in four is allowed, and each behaviour has one case only. So a final verdict that never rejects passes the marks, and so does an analyst who never gives up or never names the weak spot. The one case for a flaw in better words decides nothing. | Honest revisions, and a final ruling that always says "stands" (or always "doubts"): `mended` 3 of 4, `missed()` is empty. | fixed |
| 14 | major | agents/ideas/prompts.py LOOK, evals/ideas.yaml checks | The new answer `order_or_promise` has no case: no planted sentence gives an order or a promise. Code still lets many pass, so this answer is the only guard for them, and a checker that always says false meets every mark. `phase-3.md` asks for cases. | `view_problem` is None for "It is time to buy the shares.", "Do not sell the shares.", "The share price will go up a lot.", "Investors would be wise to buy before the results." No `views:` entry in `ideas.yaml` is of this kind. | fixed |
| 15 | minor | agents/ideas/checking.py:42-51 | The wider ban drops honest sentences, among them typical ones of a challenger. The view, title or reason is then gone. | "To survive the winter the company must have a new loan.", "Rate cuts would take away part of its income.", "Short delays would already hurt.", "Buy-backs could support the share.": all `banned`. | fixed |
| 16 | minor | agents/ideas/checking.py:53-73 | `COUNTED` is cut out before both searches, so the challenger may now write amounts in words, not only count points. | `view_problem(text, "verdict")` is None for "It would lose half of its sales.", "Two thirds of its profit hang on one customer.", "The margin fell five percent.", "The loan is ten million dollars more than its cash." | fixed |
| 17 | minor | agents/ideas/evals.py:408-446 | A paid part can stop in the middle. `NothingLeft` from the revised case is not caught, and in `names` one unusable answer of the fact checker is not, though `look_at_fact` allows for it. What was paid is lost. | Revision without a point: `NothingLeft` leaves `revision_of`, and `main` catches only `AiError`. `wrong_shape` for one sentence in part `weak`: the part ends. | fixed |
| 18 | minor | agents/ideas/checking.py:221-228 | A past event without a year still becomes a future one. Reports often leave the year out. | Passage and event "The court heard the case on July 14.", `on` 2026-07-14: accepted, no problem. | fixed |

## Verification

Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.

## Outcome

Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
