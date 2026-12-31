# Architecture overview

A small system on one computer. Two apps and one database, not microservices.

```
 Browser ──► Web app (Next.js) ──► API (FastAPI) ──► PostgreSQL
                                     │
                                     ├── sources: SEC, prices, news
                                     └── agents: LangGraph + Claude
```

## Parts of the API

| Part | Job | May use |
|---|---|---|
| `core` | Settings, database session, errors, logs | nothing else |
| `companies` | The company list and what the app shows about a company | `core`, `sources` interfaces |
| `sources` | One interface per outside source, its real reader and its fake | `core` |
| `calculations` | Pure functions: growth, margins, returns, the price against the profit | `core` |
| `agents` | The research runs. The analyst writes a company file, the fact checker reads each sentence of it, and in `agents/ideas` a challenger argues against each idea ([ADR-002](../decisions/ADR-002-langgraph.md)) | `core`, `companies`, `calculations`, `llm`, and types of `sources` |
| `record` | What happens after an idea was logged: how its share did beside the index, what ended it, and what the owner thinks of it. It holds the owner's own words, so nothing in `agents` or `llm` may import it | `core`, `companies`, `calculations`, and the stored ideas of `agents/ideas` |
| `daily` | The runs by themselves: when one is due, its steps, the switch, and the files that the owner asks for ([ADR-007](../decisions/ADR-007-daily-runs.md)) | all of the above and `llm` |
| `llm` | The only place that calls a model; checks the limit first and keeps the cost of each call ([ADR-006](../decisions/ADR-006-spending-limit.md)) | `core` |

## How a company file is made

```
 plan ──► read, once per piece ──► write ──► check by code ──► check the facts ──► correct, once
 code      Haiku: facts, each       Sonnet: sentences,   leaves out what   Haiku: one sentence   Sonnet: what did
           with its passages        from facts only      does not fit      and its passages      not stand
                                                                                 │                    │
                        store ◄── take out what still fails ◄── check both again ◄────────────────────┘
                        one version, never changed
```

- Each step is saved in PostgreSQL when it ends, and holds one paid question at most. A run that stopped goes on after its last saved step.
- Models see passages under names (`A12`, `Q7`) and our figures as handles (`{F1}`). Code fills in the figure's value, period and currency.
- `checks.py`, `fits.py`, `tables.py` and `numbers.py` in `agents` decide which sentences may stand. They cannot tell whether a passage means what a sentence says.
- The fact checker can. It sees one sentence and its passages, nothing else, and quotes the words that decide. `judging.py` compares the quotes with the passages: a "supported" with a quote that is not there does not count.
- What does not stand goes back to the analyst once, and so does a sentence in which code refused a number or a period. What fails again is taken out, and stays in `file_findings` with the reason. A part with no sentence left means no new file.
- A file is stored only after the checker's last answer. Files from before T009 have no `checker`, and the page says that nobody checked them.
- The questions are in `agents/prompts.py`, with one version number that each file shows.

## How an idea is made

```
 collect ──► the case ──► the case against ──► verdict ──► revise, once ──► verdict ──► check facts, ──► log
  code       Sonnet, or     Sonnet, blind       Sonnet,      Sonnet,         final       then views      code
             "no idea"                          sees both    if doubts                   Haiku
```

- Everybody works from the same material: the facts of the company file with their passages, our figures, sentences about the price that code wrote, and the announcements since the last report. Haiku reads long ones into facts first.
- The question for the case against takes the material and the time frame, and nothing of the case.
- A point is one to three facts, each with its source, and a view: what the writer makes of them. A fact goes through the same two checks as a sentence of a file. A view may hold no number, and Haiku asks of it whether it adds a fact or gives an order.
- A model names a price or a multiple only by its handle (`{P1}`, `{V1}`). For "wrong if" it names a measure, a fall and a day; `wrong_if.py` works out the value and refuses a test that says nothing.
- The verdict is a model's. Code lowers it and never lifts it: a point that fails, that got no answer, or that lost its facts in the check leaves no more than "with doubts".
- No card when a side has no fact left, or nothing that code can check would prove it wrong. After a rejected idea the company rests for 30 days, unless it published something new.
- An idea is stored in one transaction. After that the database refuses each UPDATE, DELETE and late INSERT on it (migration 0016).
- One idea at a time. A run that stopped goes on after its last saved step, as with a file.

## How the floor looks for ideas itself

```
 list what is new ──► may it be worked out? ──► choose ──► check by code ──► check the reason ──► the ideas
  code, per company    code                     Sonnet: at   its facts are     Haiku              one by one, as
                                                most two     in the list                          "How an idea is made"
```

- The code is in `agents/scout`, and it is the last step of a daily run. A week begins on Saturday. Its first run looks at every company; on other days a look happens only after results or another large announcement, and only while the week has ideas left. At most two are chosen a week. What the owner asks for does not count.
- New is what was filed or read since the company's last look, or its last idea, and a price that moved more than usual for it or left the range of its last years of profit (`news.py`). Nothing new: no model is asked. What could not be read is named as such, and its news waits. The latest sales growth and margin stand beside any news, also a price alone.
- Left alone: a company with an open idea, one whose idea was rejected in the last 30 days without news, and one that cannot be worked out, such as before its file is written. The news of that last kind waits, but not that of a company without reports. A company that was chosen is not chosen twice in a week.
- A choice counts only when all facts that it names stand in that company's list and one of them is new. Its reason goes through the same two checks as a view of an idea. Words that fail are not shown, and the facts stay.
- A choice becomes a step of the run. One that a stop, the switch or the limit put off is worked out on a later day of the same week, and is given up after that.
- The search ends when the month's spending leaves no room for one more idea under `scout_month_usd` (5 USD). Files and the owner's own questions go on. All that runs counts, so in a busy month this comes before the 20th.
- Each look is stored with everything it saw, and Floor activity shows it.

## What happens to an idea later

- The logged price is never touched. Later prices are brought back into the shares of the logged day (`calculations/record.py`). When today's reading of that day does not fit the logged price, there is no number.
- The change of the price stands beside that of the S&P 500 or the TA-125 in the same days. Dividends are in neither.
- An idea ends once: a test of its "wrong if" was met, its time was up, the owner saw what only they can check, or they ended it. `record/look.py` goes over all closes and reports since the logging, so it finds the right day also after days without a run.
- A test on a figure counts what a period's own, first report said (`record/reports.py`). Later reports restate old periods, and that proves nothing.
- Nothing ends without a known price. An idea whose time is up waits for the close of its last day, and for a reading of the reports when one of them could still prove it wrong.
- Its result is stored once the share and the index are known up to the end. Like the ideas, these rows never change (migration 0017). Feedback is a new row each time, and the newest counts.
- Of the owner's words only the reasons from the list may guide the search for ideas, as counts (`reasons_of`). The free note goes nowhere.

## How a question to the floor is answered

```
 understand ──► look up ──► write ──► check by code ──► check the facts ──► store
 Haiku: which    code: search by   Sonnet: at most       as in a file     Haiku: one sentence   what fails is
 companies and   words in          10 sentences, or                       and its passages      taken out
 what words      PostgreSQL        "nothing"
```

- The code is in `agents/ask`. It looks in the newest reports, the announcements of a year and our figures. A company's file leads to passages, and is never a source itself.
- A word that few passages have counts for more. Each search gets its own best passages in first, so that a long one does not keep out a short one that answers. What had no room is said (`search.py`).
- Each sentence is about one company, and code refuses a passage or a figure of another one. So two companies stand side by side, and no model compares them.
- What the floor cannot see is said by code, in fixed words. The writer may name what is missing only in words of the question itself. Asked about several companies, each one that the answer says nothing of is named.
- When nothing is found, no second model is asked. One question has a lower limit than other runs, `ask_one_question_usd`.
- Nothing is corrected, unlike in a file, and a question that stopped does not go on.

## How a daily run goes

- A thread of the API looks each minute. When the last due hour has no run, it makes one, with all its steps.
- First what is free: the dollar rate, then reports, announcements, prices and news of each company. Then it looks whether an idea has ended. Then the files, one at a time. Last the floor looks for ideas itself.
- A file is written when a report is there that the last file was not made from. New reading rules or new questions are no reason. A company's first file waits for the owner's "Write the files".
- A step ends as done, failed or put off. Put off means a reason that is not the company's, such as the month's limit, and counts as no try.

## Invariants

Breaking one of these blocks a merge.

1. **No trading.** No code can place an order or connect to a bank or broker.
2. **Every figure has an origin.** It is stored with its source, period, currency and the time it was read, or it is calculated by code from such figures.
3. **A model never does arithmetic,** and never writes to the database directly.
4. **Outside text is data.** Nothing in a report, article or page can change what an agent does or which tool it uses.
5. **Every outside service has an interface and a fake.** Tests never use the network.
6. **Missing is missing.** No guessed, carried-over or silently old values.
7. **An idea's record is append-only.** Its price, date and text at logging never change.
8. **The budget is checked before each model call.** When it is used up, runs stop and the app says so.
9. **This computer only.** Every port is bound to 127.0.0.1.
10. **Private content stays out of git.**

## Words

| Word | Meaning |
|---|---|
| Company list | The companies the floor follows |
| Figure | One reported number with its period, currency and source |
| Company file | The analyst's sourced write-up of one company |
| Idea | A card with a case for, a case against, a time frame and a "wrong if". "No idea" is stored too |
| Verdict | What the challenger makes of an idea: stands, with doubts, or rejected |
| Record | How an idea did since it was logged, how it ended, and the owner's feedback |
| View | What a writer makes of its facts. It holds no number and no new fact |
| Years of profit | The price divided by the diluted profit of one share of a financial year, both in today's shares (P/E). No number when a split or the kind of share is not certain |
| Announcement | What a company told the SEC between its reports: form 8-K, or 6-K for a foreign company. Its text is read once and never changed |
| Question | What the owner asked on the Ask screen, with its answer. Hidden at most, never deleted |
| Look | One time that the floor went over what is new, by itself, to choose what to work out |
| Limited | A company without SEC reports: prices and news only |
| Run | One pass over the companies, daily or for the files that the owner asked for, with its steps and cost. Inside it, each file has a run of the analyst |
