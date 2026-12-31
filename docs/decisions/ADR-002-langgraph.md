# ADR-002: LangGraph for agent runs, the Anthropic SDK for model calls

Status: Accepted · 30 December 2026 · Used from phase 2

## Context
A research run has several agents, a challenge, at most one revision, and a fact check that can send work back. The computer may sleep in the middle of a run, and repeating finished steps costs money.

## Decision
- LangGraph runs the steps and saves its state in PostgreSQL after each one, so a run continues where it stopped.
- Model calls go through our own `llm` part with the Anthropic SDK, where the budget, the log and the schema check are.
- LangChain's other packages are used only where a task shows the need.
- Steps, limits and permissions are plain code. A model never chooses the next step outside the graph.

## Consequences
Good: saved state, visible steps, resuming without paying twice.
Bad: a dependency to learn and keep up with. Its saved state is a second record beside our own tables, so our tables are the truth.

## Not used for Ask (T018, 31 December 2026)
A question to the floor is a short straight line that costs a few cents, so it is plain functions. One that stopped in the middle does not go on: the owner asks again.

## Alternatives
- **Plain functions.** Simplest, and right for short linear work. Here we would write saving and resuming ourselves.
- **Temporal.** Strong for long workflows, but a heavy service for one computer.

## Revisit when
The graph turns out to be a straight line, or an upgrade breaks saved runs.
