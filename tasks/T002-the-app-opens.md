---
id: T002
title: Open the app with its five screens
phase: 1
track: full
depends: T001
status: done
branch: task/T002-the-app-opens
pr: 4
done: 2026-12-30
waits:
spend: 0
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
Commit 27e4cba, clean clone, 30 December 2026, a cloud machine. Project name `verify-fresh` gave an empty database of its own.

AC1: clean clone, `make setup` and `make start` open the app and show the address
```
$ make setup   ->  Ready. Run: make verify
$ make start
Company list: the example, because there is no config/companies.local.yaml (4 companies)
The Research Floor is open at http://127.0.0.1:3100
$ curl -L http://127.0.0.1:3100/   ->  200 http://127.0.0.1:3100/today
$ docker compose build --no-cache  (exit 0); then down -v, make start: same address, 200
Cloud machines only, before this: eval "$(bash scripts/cloud_images.sh)". A normal computer does not need it.
```

AC2: five screens from the menu, mouse and keyboard, 1280 and 390 wide
```
Playwright: click each link; then reload, Tab to the link, Enter. Same results at 1280 and 390:
1280 mouse Floor activity -> /activity h1 ok; current=Floor activity overflow=0
390 keyboard tabs=3 ring="solid 2px" Companies -> /companies h1 ok; current=Companies overflow=0
390 keyboard tabs=5 ring="solid 2px" Floor activity -> /activity h1 ok; current=Floor activity overflow=0
(all 20 moves passed)   console errors: 0 []
Screenshots looked at: side menu at 1280, bottom bar at 390, visible focus ring, nothing cut off.
```

AC3: the example list; with a local file that list, after a restart
```
Example: 4 on the list: AAPL, KO, TSEM, BEZQ.TA (Bezeq marked Limited)
Wrote config/companies.local.yaml (Coca-Cola, Bezeq, Ford); make stop; make start
Company list: config/companies.local.yaml (3 companies)
screen: 3 on the list | KO Coca-Cola US | BEZQ.TA Bezeq Israel Limited | F Ford US
database: AAPL and TSEM kept, with hidden_at set; git status: clean (the file is ignored)
```

AC4: a mistake stops the start and names the line or company
```
Each run with `make start` while the app was up (make exit=2):
  - line 3 (Ford): ticker is missing
  - line 4 (Coca-Cola): the same company is on line 2 (ticker KO)
  - line 3 (Ford): market is 'UK', it must be 'US' or 'IL'
Not started, and nothing was changed. Correct the problem above, then run: make start
before and after: table md5 666d486a0fcc2964b3698699782d7642, 5 rows; API answer md5 6e3567202dd3055aa566b99c6a63fd5a
containers kept running (Up 10s before, Up 20s after)
```

AC5: ports on 127.0.0.1 only; a foreign host name is refused
```
/proc/net/tcp, state 0A (no ss or netstat; no /proc/net/tcp6 on this machine):
127.0.0.1 3100 / 127.0.0.1 8100 / 127.0.0.1 55433
docker ps: 127.0.0.1:3100->3000, 127.0.0.1:8100->8000, 127.0.0.1:55433->5432
connect 192.0.2.2 (the machine's other address), all three ports: curl-exit=7 (refused)
(one other listener, 0.0.0.0:2024, belongs to the cloud machine, not to any app container)
Host: evil.example and Host: api -> web /companies and /status: "This address is not one of this app's own." [400]
same two names -> API /companies and /health: {"error":{"code":"foreign_host",...}} [400]
Host: localhost -> [200] on both
```

AC6: database stopped: clear error on the screens, recovery when it is back
```
Five screens open at 1280, two at 390; $ docker compose stop db
each: The database is not answering. If this does not go away in a minute, run make start.
Companies already open keeps its table under that banner.
Companies opened while down: The company list cannot be read, because the database is not answering.
  It will appear here by itself when that works again.
$ docker compose start db; 15 s later, no reload (mark set before is still there on all 9 pages):
banner gone; 1280 foot line "Database connected"; both "opened while down" pages show the table
```

AC7: `make stop` keeps the data
```
$ make stop  ->  containers left: 0; volume verify-fresh_data still listed
$ make start; select id,ticker,hidden_at,created_at: all 5 rows identical before and after, e.g.
  1 | AAPL | 2026-12-30 16:56:44.788351+00 | 2026-12-30 16:56:10.305179+00
```

Also tried
```
A hidden company put back (make start while running): same row id 1, same created_at, hidden_at empty.
Empty file, and `companies: []`: the start stops with a message; the running app keeps its list.
Port 3100 taken: stops, but shows Docker's own "address already in use" and an empty "What the app said last:".
.env copied from the example with FLOOR_WEB_PORT=3101, no local list: opens on 3101 with the example.
`make stop` with a tab open: "The app has stopped." Clicking a menu link then gives the browser's own
  error page, which needs a reload after `make start`.
```
Not run: a Mac; a restart of the computer. The test suites are CI's job.

## Outcome
- `make start` opens the dark app with its five screens and the owner's company list. `make stop` keeps the data.
- The gate also covers a real PostgreSQL, the web app's types, the built app and a real browser, and the three gaps left by T001 are closed.
- After the verification, `scripts/start.sh` also says what to do when a port is taken.
- Learned: the review found that YAML drops a repeated company in silence, and that Compose reads override files the port check did not see. Both now have a test.
- Next: the owner looks at the style before T003 builds on it.
