---
id: T001
title: A failing check stops a merge
phase: 1
track: fast
depends:
status: building
branch: task/T001-the-gate
pr:
done:
waits:
spend:
---
# T001: The gate

## Brief

### Goal
Every later change is checked the same way, on a laptop and on GitHub, and cannot be merged when a check fails. (Exit criterion 6)

### In scope
1. Python and web workspaces with pinned tools and lock files, and nothing in them but what the checks need.
2. `make setup` and `make verify`: format, lint, types, unit tests, task files, secret scan.
3. A private-content check: fails when a `*.local.*` or `.env` file is tracked by git.
4. CI: one job named `verify` that runs `make verify` on each pull request to `main`. Actions are pinned to a commit, and the job can only read.
5. `scripts/tasks.py check` (the block on each task file is valid) and `scripts/tasks.py board` (prints open and done tasks).
6. `scripts/land_check.py <N>`: says READY or lists what is missing: `verify` green on the latest commit, up to date with `main`, state `done`, pull request number, no open blocker or major, one verification entry per criterion on the full track, nothing `unverified` or `not met`. It names the kind (Green, Amber, Guarded) and warns about a possible Red: a migration that drops or deletes, or a change to the product plan. It never merges.
7. Commit hooks for lint and secrets.
8. `CLAUDE.md` Commands and `testing.md` made true.

### Out of scope
The apps, Docker, any data. Lanes, slots or waiting tools. Merging automatically.

### Acceptance criteria
1. On a clean clone, `make setup` then `make verify` ends with `RESULT: pass`.
2. A planted lint error, type error, failing test, fake key, broken task block and tracked `.env` each fail `make verify` and name the cause.
3. CI runs the same command. A pull request with a planted failure is red, and the job `verify` does not count a skipped or cancelled check as passed.
4. `land_check.py` says NOT READY, with the reason, for each missing item in scope 6, and READY when all are there. An answer it cannot read is a reason not to land.
5. With `main` protected, GitHub refuses to merge the red pull request. The owner turns the protection on.

### Files likely touched
`pyproject.toml`, `package.json`, lock files, `Makefile`, `scripts/`, `.github/workflows/ci.yml`, `.pre-commit-config.yaml`, `CLAUDE.md`, `docs/process/testing.md`

### Tests
Unit tests of both scripts with sample task files and GitHub answers. The planted failures of criterion 2, each shown once in the build log.

### Risks and what to read first
- Guarded: a session that did not build it reads and merges it.
- The checks exist only once this is merged, so its own pull request is the first proof.
- `gh pr` may be refused on cloud machines. Use `gh api`.

### Questions for the owner
None.
