# The Research Floor

A personal research platform for investors. A small team of AI agents reads company reports, prices and news, builds a sourced picture of each company, brings ideas with the case against them, and writes it all up. A person makes every decision.

**It never trades.** It has no broker or bank connection. Nothing here is investment advice.

**Status:** being built. Phase 1 (real company data on screen, no AI yet) is finished: each company shows five years of figures from its reports, its share price and recent news. [Try it in 15 minutes](docs/demo-phase-1.md). Phase 2 (company files written by AI and checked against their sources; everything is read once a day by itself, and a file is written again only for a new report) is finished too: [try it](docs/demo-phase-2.md). Phase 3, ideas with the case against them, is being built. See [the plan](docs/plan/dev_plan.md).

## What makes it trustworthy

- Every figure on screen links to its source or was calculated by ordinary code.
- One agent always argues against each idea, and another checks its facts.
- Missing data is shown as missing.
- Every idea is recorded at that day's price, and the record cannot be edited.

## Stack

Python, FastAPI and Pydantic · PostgreSQL · Next.js and TypeScript · LangGraph with the Anthropic SDK (from phase 2) · Docker Compose · GitHub Actions

## Run it

You need [Docker Desktop](https://docs.docker.com/desktop/), running, and git.

```
git clone https://github.com/giladmeidan/investing-platform.git
cd investing-platform
make start
```

The first start takes a few minutes. Then open http://127.0.0.1:3100. `make stop` stops it and keeps the data.

**Your own companies:** copy `config/companies.example.yaml` to `config/companies.local.yaml`, change it, and run `make start` again. Git ignores that file. A mistake in it stops the start and names the line. A company you take off the list is hidden, not deleted.

**Company figures:** the SEC asks who reads its data. Copy `.env.example` to `.env`, put an email address after `SEC_CONTACT=`, and run `make start` again. Then press Refresh on a company, or run `make refresh` for the whole list. Prices and news come from Yahoo with the same button and need no setting.

**AI:** it is off until there is a key, and everything above works without one. Put a key from the [Claude Console](https://platform.claude.com) after `FLOOR_ANTHROPIC_API_KEY=` in `.env`, best from a workspace of its own with a monthly limit, and run `make start` again. `make ai-check` makes one tiny call, for under 1 cent. The app's own limits stand beside it in `.env`, and Floor activity shows each call and its cost.

**By itself:** while Docker runs, the app reads everything once a day, and makes up once for the time the computer slept. It writes a company file again when a new report is there. First files wait for "Write the files" on Floor activity, where the switch for the automatic runs is too.

**Another port:** copy `.env.example` to `.env` and change it there.

Everything listens on this computer only (127.0.0.1). There is no sign-in, so never open it to a network.

To change the code you also need uv, Node 24 and pnpm: run `make setup`, then `make verify`.

## How it is built

One person directs AI agents. Each change has a written brief, a builder, a separate reviewer and an automatic gate: [how work gets done](docs/process/workflow.md). The reasons behind the big choices are in [the decision records](docs/decisions/README.md).
