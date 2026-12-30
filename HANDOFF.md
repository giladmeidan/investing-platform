# Handoff

One page, 60 lines at most. Rewritten, never appended to. Finished work is in git and the task files, not here.

## Where we are

The gate (T001) and the app shell (T002) are built. `make start` opens the dark app with its five screens; Companies shows the owner's list from the database. Nothing is read from outside yet. The owner approved phase 1 on 30 December 2026.

## What a new session would get wrong

- The company list in the repository is only an example. The owner's real list is `config/companies.local.yaml` on their Mac. It never goes into git, a task file, a screenshot or a pull request.
- On a cloud machine, Docker builds need one command first: "Machine" in `docs/process/gotchas.md`.
- The browser never talks to the API. The web app does, in `apps/web/lib/api.ts`.
- After a change to the API's answers, run `make api-types`.
- Phase 1 has no AI in it, so it needs no key.

## Next

1. T003, once the owner has said yes to the look.
2. T004, then T005.

## Waiting on the owner

- Is the look of T002 the one they want?
- A contact address for the SEC in `.env` on their Mac, for T003.
