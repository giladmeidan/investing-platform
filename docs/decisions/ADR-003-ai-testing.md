# ADR-003: Recorded answers in tests, paid evaluations apart

Status: Accepted · 30 December 2026 · Used from phase 2

## Context
Model calls cost money and vary. The gate must be free, fast and repeatable, and the quality of the agents must still be measured.

## Decision
- Normal tests replay recorded model answers. They need no key and no network. A missing recording fails the test.
- Evaluations call the real model, are started on purpose, and have a hard cap per run.
- A change to a prompt, a schema, a tool or a model needs an evaluation against the stored baseline before it merges.
- A case is never loosened to pass.
- Evaluations use Haiku. The few cases for agents that write for the owner run on the model those agents really use.

## Consequences
Good: a free gate, and quality measured in numbers.
Bad: a prompt change means recording again. A recording proves that our code handles an answer, not that the model still gives it.

## Alternatives
- **Real calls in every CI run.** Costly and unstable.
- **Hand-written answers only.** They do not look like real ones.

## Revisit when
Recording again costs more than it protects.
