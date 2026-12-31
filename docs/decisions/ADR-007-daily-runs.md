# ADR-007: The API does the daily runs itself

Status: Accepted · 31 December 2026

## Context
Once a day everything is to be read, and a company file written when a new report is there. The app runs on a computer that sleeps, is shut down, and whose clock jumps when it wakes (ADR-005). Some steps cost money.

## Decision
- One thread of the API does the runs. It looks each minute whether the last due hour has a run, and never waits "for so many hours".
- However many days were missed, there is one run, for the last of them.
- Runs and steps are rows in PostgreSQL. An open step is done again after a stop, a finished one never. The paid questions inside a file are kept by LangGraph (ADR-002).
- A lock in the database holds off a second copy of the app. Another lets one company file be written at a time, whoever asked for it.
- The app spends money by itself only for a new annual or quarterly report of a company that has a file, or whose first file the owner asked for and that failed. At most three tries for the same reports, one a day, and none within six hours of the last. The limits of ADR-006 hold as before.
- Since T016 it also spends money on ideas: at most one question a day to choose, in weeks with news, and at most two ideas a week. The search stops earlier than everything else, at 5 USD a month (`FLOOR_SCOUT_MONTH_USD`), so that files and the owner's questions always have room. The switch stops it too.
- The containers come back with Docker (`restart: unless-stopped`), until `make stop`.

## Consequences
Good: no other service, and the same pace for the sources whether a run or a button asks.
Bad: nothing runs while Docker is not running, and a second process of the API would do no runs, only wait for the lock.

## Alternatives
- **The Mac's own scheduler (launchd).** Would wake nothing either, needs setting up on each computer, and knows nothing of an interrupted run.
- **A scheduler library or a queue.** One job a day does not need it, and making up a missed time once would still be our code.

## Revisit when
The app moves to a server, or a run takes so long that it meets the next one.
