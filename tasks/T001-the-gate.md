---
id: T001
title: A failing check stops a merge
phase: 1
track: fast
depends:
status: done
branch: task/T001-the-gate
pr: 2
done: 2026-12-30
waits:
spend: 0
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

## Build log
Built in the project thread itself, not by a `builder` agent. The reviewer was separate.

**Choices**
- Python 3.13, Node 24, pnpm 12, TypeScript 6 (the lint tools do not take 7 yet). gitleaks is downloaded by `make setup` and checked against a checksum written in the script.
- Each tool's settings are in one named file, so that adding a package to an app does not make a task Guarded. `package.json` and `pyproject.toml` at the top choose the gate's tools and are Guarded; those of the apps are not.
- `land_check.py` and `tasks.py` use only the standard library and also run on Python 3.9, which a Mac has. The gate loads them with 3.9.
- Tests cannot reach the network, in Python and in the web app. This computer stays reachable, for PostgreSQL.
- `apps/web` holds only that network block and its test. `apps/api` starts with T002.

**Planted failures, each run once with `make verify` in a clean clone**
```
lint error (unused import)        RESULT: fail (lint)
type error, Python and TypeScript RESULT: fail (types)
failing test                      RESULT: fail (test)
broken task block                 tasks: T001-the-gate.md: track must be fast or full
                                  RESULT: fail (tasks)
tracked .env                      private: .env is tracked by git and must not be. ...
                                  RESULT: fail (private)
fake key, committed or not        RuleID: github-pat ... RESULT: fail (secrets)
nothing planted                   RESULT: pass
```
On GitHub, a planted failing test: [red](https://github.com/giladmeidan/investing-platform/actions/runs/52790865207).

**Not done, or not verified**
- Not run on a Mac.
- `land_check.py` does not warn when only a lock file changes. Reviewers read those.

## Review

| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|
| 1 | major | `land_check.py`, `verify.sh`, `ci.yml` | Files that replace or loosen the gate are not Guarded: `GNUmakefile`, `package.json`, `.ignore`, `.gitattributes` and others | A `GNUmakefile` whose `verify` prints pass; `land_check` says Green, READY | fixed |
| 2 | major | `land_check.py`, reading the review | An open blocker can go unseen: table without its heading, text beside the table, "fixed partly" | Each of these gives READY | fixed |
| 3 | major | `secrets.sh` | A key passes with an allow comment, in a file marked `-diff`, or added in a merge commit | A fake key in each of the three ways | fixed |
| 4 | major | `conftest.py` | A proxy on this computer lets a test reach the internet | A test that opens a page, with `HTTPS_PROXY` set | fixed |
| 5 | minor | `eslint.config.mjs` | Ignored local folders fail the lint check | `playwright-report/x.js` with `var a=1;` | fixed |
| 6 | minor | `secrets.sh` | A key on any other branch fails this branch | A fake key on a second local branch | fixed |
| 7 | minor | `secrets.sh` | New files not yet added are not scanned | An untracked file with a fake key | fixed |
| 8 | minor | `pytest.ini`, `mypy.ini` | Python under `apps/` is not checked | A failing test in `apps/api/tests` | fixed |
| 9 | minor | `land_check.py`, `tasks.py` | Nothing checks that they still run on Python 3.9 | By reading | fixed |

## Outcome
- Every pull request to `main` runs `make verify` on GitHub, as the job `verify`.
- `python3 scripts/land_check.py <N>` says whether a pull request may be merged, and what is missing.
- Learned: the first review found four ways round the gate that the planted failures did not show.
- `main` is protected since 30 December 2026 (ruleset "Protect main"): a pull request, up to date, with `verify` green, for everyone. Criterion 5, shown with a planted failing test in pull request 3:
```
$ gh api -X PUT repos/giladmeidan/investing-platform/pulls/3/merge -f merge_method=squash
Repository rule violations found. Required status check "verify" is failing. (HTTP 405)
```
