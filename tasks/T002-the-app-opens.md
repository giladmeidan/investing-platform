---
id: T002
title: Open the app with its five screens
phase: 1
track: full
depends: T001
status: verifying
branch: task/T002-the-app-opens
pr:
done:
waits:
spend:
---
# T002: The app opens

## Brief

### Goal
One command starts the app. The owner sees its look and its five screens, and the company list comes from the database. (Exit criterion 1)

### In scope
1. Docker Compose with PostgreSQL, the API and the web app. `make start` and `make stop`.
2. API: settings, database session, first migration (`companies`), a health check, one error format, logs with a request number.
3. The company list read from the owner's local file, or from the example when there is none. A changed file is taken in at the next start. A company taken off the list is hidden, not deleted.
4. Web: dark style, a side menu with Today, Ideas, Companies, Ask and Floor activity. Companies lists the companies with market and a "limited" label. The others say in one sentence what will be there.
5. API types generated for the web app, with a check that they are current.
6. In the gate: tests against a real PostgreSQL, the web build, one browser journey.
7. The README's "Run it" section.

### Out of scope
Figures, prices, news, sign-in, a light style, editing the list in the app, Grafana.

### Acceptance criteria
1. On a clean clone with Docker running, `make setup` and `make start` open the app, and the output shows the address.
2. All five screens open from the menu, by mouse and by keyboard, at 1280 and 390 pixels wide.
3. Companies shows the example list. With a local file it shows that list instead, after a restart.
4. A mistake in the list file (missing ticker, the same company twice, unknown market) stops the start with a message naming the line or company.
5. Every port listens on 127.0.0.1 only, shown with the system's own port listing. A request with a foreign host name is refused.
6. With the database stopped, the screens show a clear error and recover when it is back.
7. `make stop` keeps the data.

### Files likely touched
`compose.yaml`, `apps/api/`, `apps/web/`, `config/`, `Makefile`, `scripts/`, `.env.example`, `.github/workflows/ci.yml`, `README.md`, `CLAUDE.md`

### Tests
Unit: reading the list, with each mistake. Database: the migration on an empty database, and taking in a changed list. Browser: open, move through the five screens.

### Risks and what to read first
- `overview.md` (invariants 9 and 10), ADR-001, ADR-005.
- Use ports that rarely clash: 3100 for the web app, 8100 for the API, 55433 for the database, all as settings.
- It touches the gate, so it is also Guarded.
- The owner looks at the style before T003 builds on it.

### Questions for the owner
None before the build. After it: is this the look you want?

## Build log
Built in the project thread itself, as T001 was, not by a `builder` agent. Reviewer and verifier are separate.

**Choices**
- `scripts/start.sh` builds, starts the database, runs `floor.prepare` (checks the list, then migrates, then takes the list in) and only then opens the app. A mistake in the list stops it before anything changes.
- The browser talks only to the web app, which talks to the API. Both refuse a foreign host name.
- A line at the foot of the menu and a banner on every screen say when the database, the API or the app is away. Companies retries by itself.
- `COMPANIES_FILE` falls back to the example only at its default. A typo in it is an error, so the owner never gets the example by surprise.
- The database tests and the browser journey run on a second copy of the app from the same `compose.yaml`, with its own name, ports and empty data (`scripts/test_stack.sh`). So the gate also proves the Dockerfiles.
- New tools: `httpx2` (Starlette's test client asks for it), `openapi-typescript`, Playwright 1.63.0 (the version whose browser cloud machines have), IBM Plex fonts from npm, so nothing is fetched from a font service.

**Added beyond the brief**
- The three gaps the reader of T001 left: browser tests are `*.spec.*` and unit tests `*.test.*`, each found anywhere in the web app; `land_check.py` sees an open finding written in prose or under another heading; more files that can loosen the gate are Guarded.
- `scripts/cloud_images.sh`, because Docker builds on cloud machines do not trust their proxy.

**Not done, or not verified**
- Not run on a Mac.

## Review
| # | Severity | Where | What is wrong | How to see it fail | Status |
|---|---|---|---|---|---|
| 1 | major | `apps/api/floor/companies/list_file.py:84` | YAML keeps the last of two equal keys, and nothing checks for that. A second `companies:` part, or a forgotten `-` between two companies, silently drops companies from the list, and those already in the database are hidden. Criterion 4 promises a stop that names the line. Two parts of different length crash with a `zip()` traceback | A list with `companies:` and company A, then `companies:` and company B: `make start` says "(1 companies)" and opens, A is gone. The same with one `- ` left out between two companies written over several lines | fixed |
| 2 | major | `.gitignore:5`, `scripts/private_files.py:14`, `.env.example:8` | `COMPANIES_FILE` may name any file in `config/`, but git ignores only `*.local.yaml` and the private check knows only `.local.`. The owner's list under another name can be committed to this public repository with every check green (invariant 10). `companies.local.yml` is not ignored either | Copy the example to `config/mine.yaml`, `git add config/mine.yaml`, `make private`: "none of the 129 tracked files is private" | fixed |
| 3 | major | `scripts/tests/test_compose.py:12`, `scripts/land_check.py:46` | The guard on 127.0.0.1 reads only `compose.yaml`, but Compose also merges an override file by itself. Only the name `compose.override.yaml` is Guarded; `compose.override.yml`, `docker-compose.override.yml` and `docker-compose.override.yaml` are not, and the test passes with any of them. An `include:` in `compose.yaml` is not looked at either (invariant 9) | Add `compose.override.yml` with the web port `0.0.0.0:3999:3000`: `test_compose.py` passes, `docker compose config` shows `host_ip: 0.0.0.0`, and `is_guarded` says False | fixed |
| 4 | minor | `compose.yaml:56` | Settings with common names are taken from the shell that runs `make start`. `API_TIMEOUT_MS` is one that agent sessions may already set, here to 600000, so the 8 second limit became ten minutes and a hanging API is not reported | `API_TIMEOUT_MS=600000 make start`, `docker pause research-floor-db-1`, then ask `/status`: no answer in 50 seconds. With 8000 a hanging API is reported after 8 | fixed |
| 5 | minor | `apps/api/floor/companies/list_file.py:34` | A `sec_id` too large for the database passes the check. The start then stops with a long traceback that names no line, after the check was meant to be over | `sec_id: 99999999999999999999` in the list, `make start`: `NumericValueOutOfRange` | fixed |
| 6 | minor | `compose.yaml:35` | The API's published port also accepts the host name `api`, which is not a name of this computer (ADR-005). A network's own name server could point `api` here. The tests use the default setting, so they do not see it | `curl -H 'Host: api' http://127.0.0.1:8100/companies` answers 200 with the list | fixed |

## Verification

## Outcome
