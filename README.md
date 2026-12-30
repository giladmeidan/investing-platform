# The Research Floor

A personal research platform for investors. A small team of AI agents reads company reports, prices and news, builds a sourced picture of each company, brings ideas with the case against them, and writes it all up. A person makes every decision.

**It never trades.** It has no broker or bank connection. Nothing here is investment advice.

**Status:** being built. Phase 1 (real company data on screen, no AI yet) is next. See [the plan](docs/plan/dev_plan.md).

## What makes it trustworthy

- Every figure on screen links to its source or was calculated by ordinary code.
- One agent always argues against each idea, and another checks its facts.
- Missing data is shown as missing.
- Every idea is recorded at that day's price, and the record cannot be edited.

## Stack

Python, FastAPI and Pydantic · PostgreSQL · Next.js and TypeScript · LangGraph with the Anthropic SDK (from phase 2) · Docker Compose · GitHub Actions

## Run it

Not runnable yet. Task T002 adds the first version of the app and fills in this section.

## How it is built

One person directs AI agents. Each change has a written brief, a builder, a separate reviewer and an automatic gate: [how work gets done](docs/process/workflow.md). The reasons behind the big choices are in [the decision records](docs/decisions/README.md).
