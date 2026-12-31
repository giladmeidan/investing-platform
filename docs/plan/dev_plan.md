# Development plan

Version 1.0 · 30 December 2026 · Scope comes from [the product plan](../product/product_plan.md).

Each phase ends with a demo the owner runs in about 15 minutes. A phase is finished when the owner says so. Later phases are sketches: they are planned when they start, with what the earlier ones taught.

## Phase 1: Real data on screen (no AI): finished 30 December 2026

What we learned is in [the retro](retro-phase-1.md).

| Task | What the owner can try | Track |
|---|---|---|
| T001 The gate | See a failing check stop a merge | Fast |
| T002 The app opens | Open the dark app with its five screens | Full |
| T003 Company figures | Read five years of figures, each linked to its report | Full |
| T004 Prices and charts | See prices and charts for US and Tel Aviv companies | Full |
| T005 News | Read recent news per company | Full |

**Exit criteria**
1. One command starts the app on the owner's Mac.
2. Every company on the owner's list opens, and shows figures where it files with the SEC.
3. Every figure links to the report it came from.
4. Missing and old data is labelled. Tel Aviv prices are in shekels, not agorot.
5. With the network off, the app still opens and shows the last data with its date.
6. A failing check stops a merge.

## Phase 2: One true company file: accepted 31 December 2026

What we learned, and which criteria were not shown, is in [the retro](retro-phase-2.md). Approved 30 December 2026. The rules, the checked facts and the cost estimate are in [phase-2.md](phase-2.md).

| Task | What the owner can try | Track |
|---|---|---|
| T006 The spending limit | Make one tiny AI call, see its cost, then see the limit refuse the next | Full |
| T007 Report text | Read a report's main parts inside the app, without AI | Full |
| T008 The first company file | Press "Write the file" and read it, each sentence with its source | Full |
| T009 The fact checker | See what was corrected or taken out, and how many planted mistakes were caught | Full |
| T011 The missing company figures | See the cash flow of each quarter, and an operating profit that no report names | Full |
| T010 The floor runs by itself | See what was caught up after the Mac slept, and what it cost | Full |

**Exit criteria**
1. Every company on the owner's list that files with the SEC has a company file, and the others say why they have none.
2. Every sentence of a file opens the passage or figure it came from.
3. No file is shown as checked unless the fact checker finished, and it meets its marks: every planted wrong number caught, at least 9 of 10 other planted mistakes, at most 1 of 10 true sentences removed.
4. No call can pass the limits: 7 USD a month for running, 3 for testing, 0.50 for one run. Floor activity shows what was spent.
5. A new report is picked up without the owner, also after the Mac slept. Nothing new costs nothing.

## Phase 3: Ideas and daily use

Approved 31 December 2026. The rules, the checked facts, the marks and the cost estimate are in [phase-3.md](phase-3.md). It starts when T010 and T011, the missing company figures, are merged.

| Task | What the owner can try | Track |
|---|---|---|
| T012 Announcements | Read what a company announced since its last report, without AI | Full |
| T013 The price against the profit | See how many years of profit the price is, beside the company's last five years, without AI | Full |
| T014 An idea with both sides | Press "Look for an idea" on a company, and get a card or "no idea here" | Full |
| T015 The record and feedback | See how each idea did against its market, rejected ones too, and say if it was useful | Full |
| T016 The floor brings ideas | Find on Saturday what the floor looked at and chose without being asked | Full |
| T017 The daily note | Read each trading day what is new about the companies | Full |
| T018 Ask the floor | Ask a question and get an answer with sources, or that the floor cannot see it | Full |
| T022 The Saturday meeting | Read the week on Saturday, and what happened to the ideas in the daily note. Split from T017 | Full |

**Exit criteria**
1. An idea card shows the case for, the case against, what would prove it wrong, its time frame, and the price that day. Every fact on it opens its source.
2. No idea is shown without the challenger's answer and a finished fact check. Rejected ideas stay visible.
3. The price, date and text at logging can never change, in the database too. Each idea's result is shown beside its market's index.
4. The floor looks for ideas once a week by itself, and "no idea this week" is a normal result.
5. Today shows a note on trading days and the Saturday meeting. A day without news costs nothing.
6. Ask answers from what the app holds, with sources, or says that it cannot see it.
7. All of it fits in the limits: 7 USD a month for running, 3 for testing, 0.50 for one run.

## Phase 4: Ready to show (sketch)

T019 the full 30 evaluation cases against agreed marks · T020 demo mode with sample data, no key and no cost · T021 the diagram, decision notes and walk-through
