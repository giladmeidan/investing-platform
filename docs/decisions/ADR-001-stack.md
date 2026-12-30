# ADR-001: Python API, Next.js web app, PostgreSQL

Status: Accepted · 30 December 2026

## Context
The platform must be useful to one person and also show professional engineering. AI and data work is strongest in Python. The screens need charts and streaming answers.

## Decision
- API: Python, FastAPI, Pydantic, SQLAlchemy, Alembic migrations.
- Web: Next.js, TypeScript, Tailwind. Types for the API are generated from it, never written by hand.
- Data: one PostgreSQL database. No second store until a task needs one.
- One repository, two apps, started with Docker Compose.
- Versions are pinned in lock files. T001 and T002 choose the current stable ones.

## Consequences
Good: common, well-documented tools; one place for data; types checked from database to screen.
Bad: two languages and more parts than a one-person tool strictly needs.

## Alternatives
- **SQLite and server-made pages.** Simpler and enough for one user, but shows less, and the agent runs need PostgreSQL's features.
- **Microservices, Kafka, Kubernetes.** No problem here needs them.

## Revisit when
A part must scale or be deployed separately from the rest.
