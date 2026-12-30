# Architecture overview

A small system on one computer. Two apps and one database, not microservices.

```
 Browser ──► Web app (Next.js) ──► API (FastAPI) ──► PostgreSQL
                                     │
                                     ├── sources: SEC, prices, news   (phase 1)
                                     └── agents: LangGraph + Claude   (phase 2)
```

## Parts of the API

| Part | Job | May use |
|---|---|---|
| `core` | Settings, database session, errors, logs | nothing else |
| `companies` | The company list and what the app shows about a company | `core`, `sources` interfaces |
| `sources` | One interface per outside source, its real reader and its fake | `core` |
| `calculations` | Pure functions: growth, margins, returns | `core` |
| `agents` (phase 2) | The research runs | `core`, `companies`, `calculations`, `llm` |
| `llm` | The only place that calls a model; checks the limit first and keeps the cost of each call ([ADR-006](../decisions/ADR-006-spending-limit.md)) | `core` |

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
| Idea | A card with a case for, a case against, a time frame and a "wrong if" |
| Limited | A company without SEC reports: prices and news only |
| Run | One pass of the agents, with its steps and cost |
