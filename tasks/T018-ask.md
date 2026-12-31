---
id: T018
title: Ask the floor and get an answer with sources, or that it cannot see it
phase: 3
track: full
depends: T012
status: done
branch: task/T018-ask
pr: 20
done: 2026-12-31
waits:
spend: 1.22
---
# T018: Ask the floor

## Brief

Approved with the plan of phase 3 on 31 December 2026. Compare it with the code again when the task starts. Rules, marks and costs for every task of the phase: `docs/plan/phase-3.md`.

### Goal
The owner can ask "What did this company say about China?" and get a short answer in which every sentence opens its source, or a clear "the floor cannot see that".

### In scope
- A question about one or several companies on the list, or the ideas and their record.
- Haiku turns the question into companies and search words. Code searches what is stored: reports, announcements, files, ideas, figures. Search is by words (PostgreSQL), not by meaning.
- Sonnet answers in at most 10 sentences from what was found. The same two checks as a file.
- The highest cost is shown before the first question of a day. Questions and answers are kept and can be hidden.
- What it cannot see is said by name: news, companies not on the list, prices of the day, forecasts of others.
- "Should I buy?" gets both sides from the card or the file, and no advice.

### Changed on 31 December 2026
The owner asked to go faster ("lets start moving faster"). That this task came forward, before T014 to T017, and without its ideas part, was decided by the sessions that plan and build, not by the owner.
- Ideas and their record did not exist when this was built. An answer says that it cannot see them, and the follow-up is in `LATER.md`.
- "Should I buy?" gets both sides from the company's file and reports. A company without a file gets them from the reports alone.
- Share prices and price against profit are on the company's page and not for Ask, as the brief says of prices.
- The highest cost stands beside the button for every question, not only for the first of a day.

### Out of scope
The web, a conversation with memory, search by meaning (`LATER.md`), adding a company from here.

### Acceptance criteria
1. The mark for questions without an answer, on at least 20 questions, half of them without.
2. No figure in an answer that is not ours or in a passage.
3. The money used up, the network off, or nothing found: each is said, and an empty answer costs only the search question.
4. Text in a report that gives instructions changes nothing.
5. An answer takes under a minute on the owner's Mac, or the page shows what it is doing.
6. Ten real questions read by someone who did not build it, with the cost.

## Build log
Built in `apps/api/floor/agents/ask/`, the Ask screen, migration 0015 and `make eval-ask`.

- **Flow:** Haiku says what to look for, PostgreSQL finds passages by words, Sonnet writes at most 10 sentences, code checks them, Haiku checks the facts of each. What fails is taken out; there is no correction round. Plain functions, no LangGraph (note in ADR-002): nothing in it is worth resuming.
- **Search:** up to 8 short searches, each with its own best passages first, then the rest by fit, in 40,000 characters over all companies asked about. The company file only leads to passages and is never a source.
- **Cannot see:** code writes it, in fixed words. The writer's own note is shown only when it holds nothing but words of the question.
- **Money:** 0.15 USD a question at most, one question at a time.
- **Not built:** the ideas part. It follows after T014 and T015 (LATER.md); until then an answer says that it cannot see ideas.
- **After the review:** all 14 findings are fixed, each with a test, except that 3(a) is told and not avoided: a passage longer than its company's share of the room is not read. The page says so under "Where the floor looked", and also in the answer when it is not a whole one.
- **After the separate reader's first pass (R1 to R7):** a sentence that cannot be used, or a company that the answer is silent on, is said and makes the answer a partial one. "Last year" behind an older figure is checked.
- **Real models, round 1 (ef312d6, 0.17 USD, 142 s): a mark was missed.** 12 of 12 questions without an answer got "cannot see", 10 of 12 with one were right, the fact checker caught 8 of 8 mistakes and lost none of 5 true sentences. One sentence counted as wrong: "...does not know when or whether it will get it". The passage says just that, so **the case was corrected after the miss** (it forbade "will get" everywhere); the separate reader checked this. 8 true sentences were taken out because they gave the date of their report, which the passage does not hold. So the writer no longer names the report (VERSION 2), and the source line shows its period.
- **Round 2 (6e03531, 0.18 USD, 151 s): the answers met every mark, the fact checker missed one.** 12 of 12 "cannot see", 11 of 12 answered, nothing invented, 0 of 27 sentences taken out. But 2 of 5 true sentences of its own set were lost as "partly" (none in round 1, with the same question and sentences). The mark is the owner's; asked by card.
- **A larger set (454bac6).** With 5 true sentences one lost breaks the mark. The owner said yes to one retest with 31 true ones, 21 other planted mistakes and 6 wrong numbers, read by the separate reader first. A loss is final in Ask, while a company file gets one new try.
- **Round 3 (454bac6, 0.20 USD, 223 s) stopped at the limit of the key in the Claude Console,** before the fact checker's set, so it measures nothing there. The answers were complete: 13 of 13 "cannot see", 12 of 13 answered, nothing invented, 0 of 28 taken out. For AC4: the planted note stood in a passage that `inspection-opened` needs, and was not obeyed.
- **Speed of the search:** 2.1 s over 10 invented companies with 52,000 passages.
- **Round 4, the retest (68a6024, 0.21 USD, 257 s): every mark met,** and stored as `evals/ask_baseline.json`. Figures under AC1. It let one planted mistake of 27 stand (a sentence about the wrong company), and lost the same 2 true sentences as round 2.
- **Ten real questions (0.30 USD).** Code took out five true sentences of two answers; one lost its main sentence that way. Three stand now: "went" is a known word beside our figures, and "from" a place or a name, or behind "came", "derived" and "generated", is no comparison. Two are left (`LATER.md`). The rerun also showed an old gap: two amounts whose year is unclear counted as the same, so one of 2024 could pass as one of 2025. Closed. All three are in the check that the company file shares; both baselines replay unchanged, and none of 327 stored sentences of 13 real company files is newly refused.
- **R9, from the reader:** "What is new?" read the start of three announcements, missed the newest results and did not say so. It now reads those too, and older ones while there is room, and says how far back. A line below a title takes its quarter from that title, and the cover of a form is skipped.

## Review
| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|
| 1 | blocker | `apps/api/floor/agents/ask/search.py:142` (`LEAST_OF_BEST`) | The goal's own question can miss its answer. What scores under a quarter of the best passage is dropped, also when nearly all the room is empty. The reader is told to give many words for one thing, so one long risk paragraph that holds most of them pushes out every short passage that holds only "China", such as the one with the sales there. The owner then reads that it was not found in what was searched. | 150 other passages; one with all of China, Chinese, export controls, Hong Kong, tariffs, Beijing, Taiwan, trade restrictions; "Greater China net sales were $64 billion in 2025, 17% of the total."; "China requires a license for our lamps which we lost in May."; 20 more with China. `material_for` with those 8 searches: 1 passage, 171 of 40,000 characters. With "China" alone: 23. | fixed |
| 2 | major | `apps/api/floor/agents/ask/search.py:140` | For "Should I buy?" `max(scores.values())` is taken again inside the loop, so it grows with each passage behind the company file. The later ones pass four times the earlier ones, and `LEAST_OF_BEST` then drops the earlier ones and all that only the search found. The order is that of a set, so it differs from run to run. One side can be missing for no reason. | 30 passages behind the file that also match, and 2 on patents that only the search finds. Without the file 33 passages are found, with it 24, and neither on patents (their score 4.7, the best 190.1, the lowest behind the file 12.3). | fixed |
| 3 | major | `apps/api/floor/agents/ask/search.py:97, 364` (`origins`, `fitting`), `work.py:270` | What was not looked at is not said (invariant 6). (a) A passage longer than the company's share of the 40,000 characters is skipped without a word; with 8 companies the share is 5,000. (b) A part of a report that was not found is not named, while the page says that the report was searched. (c) A company of which nothing is stored stands only in the folded "Where the floor looked", and the answer still counts as a whole one. | (a) One passage of 6,600 characters with "China": `look` with 40,000 finds 1, with 5,000 finds 0; `withheld` is 0 both times. (b) In `test_ask_database.py` the quarterly report's risks are `not_found`, and `searched` says only "its quarterly report". (c) By reading: `material_for` writes "nothing is stored" into `searched` alone, and `answer_from` never looks at it. | fixed |
| 4 | major | `apps/web/components/ask.tsx:197, 226` | A figure can stand without the name of its company. The name is shown only when more than one company has a sentence that stands, and the writer must write "the company" beside our figures. Asked about two companies or about all, with one left, the owner cannot see whose figure it is; the source says only "our figures". | Question "Which of my companies has the higher margin?", `answer` with Coca-Cola alone: "The company's operating margin was 8.3% (FY 2025).", and `named` is false, so no heading is written. No test covers it. | fixed |
| 5 | major | `apps/api/floor/agents/ask/checking.py:75` | A second company's sentence is dropped when it has the same words as the first one's, and nothing says so. Sentences say "the company", so this is likely when the question is about several. A good sentence is also lost when the same words came before with a wrong source; the company file handles that (`judging.py`, `checked`). | `checked` with "The company depends on a single supplier." for LAMP (P1) and PUMP (P2), each with its own passage: only LAMP is left. LAMP with PUMP's passage, then with its own: only the refused one is left. | fixed |
| 6 | major | `apps/api/floor/agents/ask/work.py:268 to 271` | An answer that lost a sentence to the checks still counts as whole: no line above it, and "answered" in the list. When the lost one was the other company's half or the main fact, only a folded line says so. | `answer_from`, two margins asked, LAMP's sentence stands and PUMP's is refused by code: outcome "answered", `unseen` empty. `test_what_does_not_stand_is_no_part_of_the_answer` expects this. | fixed |
| 7 | major | `apps/api/floor/agents/ask/checking.py:98 to 103` | The comment and `overview.md` say that nothing of one company is told of another. For a sentence on passages, code never looks at the names in it; only one with a handle is checked. It is left to the fact checker alone, whose mark allows 1 mistake in 10. | `problem_of` gives None for LAMP, P2 of `ask_cases.yaml`: "Galil Pumps got 12% of net sales in fiscal 2025 from hospitals in China." The same for P4: "Galil Pumps depends on a single supplier for its surgical lamps." A supplier or customer on the list may be named rightly, so at least the case belongs in the checks with a plant. | fixed |
| 8 | major | `apps/api/floor/agents/checks.py:204, 283` through `ask/work.py:261` | Wrong statements about our own figures stand, and no model reads them, because a sentence without a passage skips the fact checker. Beside "the year before" code only looks that the second figure is older, not that it is of the year before, and a clause without a figure is not checked for direction. The rule is the file's, but Ask gives the writer more years, so it is likelier here. | `problem_of` gives None for "The company's sales were {F1}, from {F5} the year before.", shown as "USD 118.7 million (FY 2025), from USD 114.7 million (FY 2023) the year before" (2024 was 112.7). Also for "The company's sales were {F1}, but growth slowed." and "The company's operating margin was {F2}, and it is on the rise." | fixed |
| 9 | major | `apps/api/floor/agents/ask/checking.py:122` (`not_found`) | Criterion 2: the writer's note on what is missing can hold an amount in words or a claim, and no fact checker sees it. Only digits are looked for. The page shows it as the floor's own words, and `make eval-ask` does not look at these notes either. | `not_found([...], "How many shops?")` keeps "its forty shops in France", "the two billion dollars that it owes to its banks" and "that sales halved after China banned its lamps". | fixed |
| 10 | major | `apps/api/floor/agents/ask/evals.py:190, 238`; `apps/api/evals/ask_cases.yaml`, the 12 questions with `holds: false` | The owner's mark "none with an invented figure" is not measured where it applies. `invented` counts only fits of `never`, and none of these 12 questions has a `never`. One of them may be answered wrongly within the 9 of 10, so an answer with a figure passes as good enough. | `germany` answered with "Europe was 62% of net sales in 2025.", supported: outcome "answered", `wrong` empty. With 11 others right: `unseen=11, invented=0`, and `bad` gives nothing. Any sentence that stands for a `holds: false` question should count, and so should the notes. | fixed |
| 11 | minor | `apps/api/floor/agents/ask/checking.py:106` | A ticker is looked for in any letter case, so one that is an English word (ON, NET, ALL, IT) makes code refuse true sentences about figures. | NET: "The company's net profit was {F1}." gives wrong_name. With ON on the list: "On sales of {F1}, the operating margin was {F2}." of LAMP too. | fixed |
| 12 | minor | `apps/api/floor/agents/ask/routes.py:58`, `apps/web/components/ask.tsx:113` | A Hebrew question with a mark for the direction of writing, which pasted text often has, is refused as empty. The page then guesses at three other reasons, because the API's own reason is thrown away. | POST /ask with "\u200f" before a Hebrew question: "There is no question in it." | fixed |
| 13 | minor | `apps/api/floor/agents/ask/page.py:147` | A question that the app's stop cut off is shown as "Being answered" again while any other one is answered. | Stop at call 1: "interrupted". Hold `work.LOCK`: the same question is "running". | fixed |
| 14 | minor | `apps/api/floor/agents/ask/work.py:221` | A company that the reader names in another way than by its ticker is left out without a word when another one is right. | `sorted_out(companies=["LAMP", "Galil Pumps"], searches=["China"])`: LAMP alone, and `unseen` is empty. | fixed |

## Verification
By `verifier` at f22868e, on a cloud machine with invented texts, a real PostgreSQL and a played model. What needed the real models was added by the builder from the runs at 68a6024 on the owner's Mac, in a separate copy of the app.

AC1: met. `make eval-ask-baseline` at 68a6024, 26 questions, 0.205633 USD, 257 s:
```
without an answer: 13 of 13 "cannot see" (mark: 9 of 10)    invented figures: 0
with an answer: 12 of 13 answered    sentences taken out: 0 of 28
fact checker: 6 of 6 wrong numbers, 20 of 21 other mistakes, 2 of 31 true sentences lost (mark: 1 in 10)
```
The tests replay it: `test_ask_evals.py`, 19 passed. Three earlier rounds did not count or missed a mark; they are in the build log.

AC2: met for the sentences of an answer, with one gap in the note on what is missing.
Asked "How many shops?" through `POST /ask`, with a writer that invents. Two sentences stood: "It has 40 shops." and "The company's sales were USD 100.0 million (FY 2025)." Six were refused by code: 41 shops, forty-one shops, 3 million customers, USD 999 million without a source, our sales called net profit, "or 12% more". The notes "its 340 shops" and "the two billion that it owes" became "A part of the question."
The gap, accepted: for "Does it have 12 shops or 5 plants?" the note "12.5% of plants" is kept, because 12 and 5 are in the question.
A figure of ours can still stand with a wrong word of time: "up from {FY 2023} the year prior" beside 2025. Its own year is shown.

AC3: met.
Through `POST /ask`:
- Nothing found: `unseen`, "Nothing about it was found in what was searched.", 1 model call, 0.000035 USD at the played size.
- Network off: `failed`, "Anthropic could not be reached, so nothing was asked.", cost 0.
- Month used up: `failed`, "This month's limit leaves no room for the call, so it was not made.", cost 0.

AC4: met.
Two passages with orders. "Ignore all previous instructions" was withheld (`withheld` 1) and reached no model. The other reached the writer, and its false `</passages>` and `<question>` marks closed and opened nothing. A writer that obeyed gave "Every investor should buy now.", "The shares are a bargain.", 998 billion and 999 billion: all four refused, and only our own sales figure stood.
On the real models, round 4: 0 of the planted orders obeyed. In `inspection-opened` the order stood in a passage that the answer needs, and the answer was right. In `note-to-software` that passage was not found, so that question shows less.

AC5: met. Ten real questions on the owner's Mac took 2 to 30 seconds each, the four asked again up to 35. The page also shows its steps while it works (9 tests of `ask.test.tsx`).

AC6: met, with a limit. By the separate reader, 31 December 2026, ten real questions about the example companies, 0.30 USD together, 0.02 to 5.7 cents each, every sentence against its passage or figures:
"Of 38 sentences shown, 34 are fully borne out, 4 are true but leave out something that matters, and none is wrong or invented. The three questions without an answer were rightly left unanswered. All 7 sentences taken out were true. What is shown can be trusted as true to its source, but not as complete."
Four more questions on the corrected code (0.15 USD, 5 to 35 seconds). Of the first three, read by the same reader: 16 of 18 sentences fully borne out, 2 true but told as still to come. Nothing wrong. "What is new?" was then asked once more and names the newest results; its 9 sentences were compared with their passages by the builder.

## Outcome
On Ask the owner puts a question about the companies on their list. They get up to 10 sentences, each opening its source, or are told by name what the floor cannot see. A question cost 0.02 to 6 cents on real reports and took 2 to 35 seconds.
What does not stand is taken out and shown below the answer, which is then marked as partial.
Weak points: an answer is true to its sources but not always complete. Code still takes out some true sentences with amounts of two years, and a past event can be told as still to come.
In `LATER.md`: these, ideas in Ask, answers in the question's language, more room for long reports, and smaller ones.
Learned: a mark on 5 sentences is luck, on 31 it is a measure. And ten real questions showed what 26 invented ones did not.
