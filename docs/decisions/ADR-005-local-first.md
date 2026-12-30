# ADR-005: Runs on the owner's computer, without sign-in

Status: Accepted · 30 December 2026

## Context
One user, private content, a small budget.

## Decision
- Everything runs in Docker on the owner's computer. Every port is bound to 127.0.0.1.
- There is no sign-in. Because of that, the app must never listen on another address.
- The API accepts requests only for local host names, so a web page the owner visits cannot reach it by a trick.
- Keys live in `.env`, which git ignores.

## Consequences
Good: private, free and simple.
Bad: nothing runs while the computer sleeps, so missed runs must be caught up. No use from a phone.

## Alternatives
- **A cloud server.** Always on, but costs money and needs sign-in and care.

## Revisit when
The owner wants it on a phone or always on. Sign-in comes first then.
