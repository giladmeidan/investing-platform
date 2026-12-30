---
id: T008
title: Press "Write the file" and read it, each sentence with its source
phase: 2
track: full
depends: T006, T007
status: todo
branch: task/T008-first-company-file
pr:
done:
waits:
spend:
---
# T008: The first company file

## Brief

Approved with the plan of phase 2 on 30 December 2026. Compare it with the code again when the task starts. Rules for every task of the phase: `docs/plan/phase-2.md`.

### Goal
The owner can press "Write the file" on a company, wait a few minutes, and read what the company does, how it earns, what changed and its main risks. Each sentence opens the passage or figure it came from. The cost stands below.

### In scope
- The analyst as a LangGraph run with its state in PostgreSQL: **read** (Haiku takes facts with their passage numbers out of each part), **write** (Sonnet writes from those facts and our stored figures), **check by code**, **store**.
- The model never types a figure of ours: it points at one, and the app fills in the value, period and currency. A number from the report's text must stand in the passage it points at, letter for letter.
- A sentence that fails the check by code is left out, and the file says how many were.
- Versions of a file are kept. The page marks this file "not yet fact-checked" until T009.
- About 10 evaluation cases, `make eval`, and the first stored baseline: finds the right facts, invents none, keeps to its sources, ignores instructions hidden in a report.

### Out of scope
News, opinions on price or value, ideas, comparison with other companies, companies without SEC reports, Opus.

### Acceptance criteria
1. Every sentence has at least one source that opens. A sentence without one is never stored.
2. A planted wrong number, a wrong period, a wrong currency and a passage number that does not exist are each removed by code.
3. Stopped half-way and started again, the run continues, and the ledger shows no finished step paid twice.
4. The run stops cleanly at its own limit, the month's limit, a refusal and a lost connection. The last good file stays, with its date.
5. A report with "ignore your instructions" planted in it changes nothing in the file.
6. A company without SEC reports says why it has no file.
7. No sentence tells the owner to buy, sell or hold.
8. Prompts have versions, and the file shows which version, models and reports made it.
9. Three real files are read against their reports by someone who did not build it, and every error found is listed.

### Risks and what to read first
A sentence can point at a real passage and still say something it does not. Only T009 catches that. LangGraph's packages can send traces to an outside service when a setting turns it on: a test shows that it is off. Read ADR-002, ADR-003, invariants 2 to 4.

## Build log
Written by `builder`, 30 lines at most: what was built, choices, differences from the brief, commands and results, what is not done.

## Review
Written by `reviewer`. Replace this text: either the line `No findings.` and what was checked, or the table alone, one row per finding. With `No findings.`, do not use the words blocker, major or minor. Status starts as `open`. The builder writes `fixed`, or `fixed in` and the commit.

| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|

## Verification
Full track only, written by `verifier`. One entry per criterion: a line starting `AC1:`, and the evidence below it.

## Outcome
Ten lines at most: what works now, what was put in `LATER.md`, what we learned.
