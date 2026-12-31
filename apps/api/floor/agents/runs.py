"""Starts a run of the analyst, goes on with one that stopped, and says how one stands."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from threading import Thread
from typing import Literal, get_args

from psycopg import Connection
from psycopg.rows import DictRow
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from floor.agents.graph import Analyst, NothingLeft, PartEmpty, work
from floor.agents.material import texts_of
from floor.agents.models import FileRun
from floor.agents.prompts import VERSION
from floor.agents.saved import connect, saver
from floor.companies.models import Company, ReportPart
from floor.core import locks
from floor.core.settings import Settings
from floor.llm.ask import Asker, off_because
from floor.llm.ledger import Run
from floor.llm.problems import SAID, AiError
from floor.llm.problems import Problem as AiProblem

log = logging.getLogger("floor.agents")

# With a company's id: whoever works on its file holds this. With 0: whoever works on any file,
# because one is written at a time.
LOCK, ANY = 20_061_231, 0
Problem = AiProblem | Literal["nothing_left", "part_empty", "fault"]
WORDS: dict[str, str] = {
    **{str(name): said for name, said in SAID.items()},
    "nothing_left": "Nothing the models wrote passed the check, so there is no new file.",
    "part_empty": "A part had no sentence left after the checks, so there is no new file.",
    "fault": "Something unexpected happened in the app. The logs of the API say what.",
}
# After these the same question would only meet the same end, so a new try begins anew.
FINAL = ("run_limit", "nothing_left", "part_empty", "cut_off")

Start = Callable[[Callable[[], None]], None]
Busy = Literal["this_one", "another", "not_wanted"]
SAID_OF_BUSY: dict[Busy, str] = {
    "this_one": "It is being written already.",
    "another": "Another company's file is being written, and one is written at a time. "
    "Load this page again in a few minutes.",
    "not_wanted": "There is nothing to write any more.",
}


def in_background(work: Callable[[], None]) -> None:
    Thread(target=work, name="analyst", daemon=True).start()


def why_not(session: Session, company: Company, settings: Settings) -> str | None:
    """Why no file can be written now, in words. None: it can."""
    if company.reports == "none":
        return (
            f"{company.name} files no reports with the SEC, the only reports this app can read. "
            "So there is nothing to write a file from."
        )
    texts = [one.id for one in texts_of(session, company)]
    if not texts:
        return "The text of its reports was not read yet, or could not be. Refresh reads it."
    found = select(ReportPart.id).where(ReportPart.text_id.in_(texts), ReportPart.state == "found")
    if session.scalars(found).first() is None:
        return "None of the main parts was found in its reports, so there is nothing to write from."
    if problem := off_because(settings):
        return SAID[problem]
    return None


def is_running(session: Session, company_id: int) -> bool:
    """Asks the database who holds the lock. A run whose app has stopped holds none."""
    return locks.is_held(session, LOCK, company_id)


def busy(session: Session, company_id: int) -> Busy | None:
    # This one first: it holds both locks.
    if is_running(session, company_id):
        return "this_one"
    return "another" if locks.is_held(session, LOCK, ANY) else None


def last_run(session: Session, company_id: int) -> FileRun | None:
    return session.scalars(
        select(FileRun)
        .where(FileRun.company_id == company_id)
        .order_by(FileRun.started_at.desc())
        .limit(1)
    ).first()


def can_go_on(session: Session, company: Company, run: FileRun | None) -> bool:
    """A run that stopped before its end, with the same reports and the same questions."""
    return (
        run is not None
        and run.state != "done"
        and run.problem not in FINAL
        and run.prompts == VERSION
        and run.text_ids == text_ids(session, company)
    )


def text_ids(session: Session, company: Company) -> str:
    return " ".join(str(one.id) for one in texts_of(session, company))


def start(
    engine: Engine,
    settings: Settings,
    asker: Asker,
    company_id: int,
    go: Start = in_background,
    wanted: Callable[[], bool] = lambda: True,
) -> Busy | None:
    """None: it was started. Otherwise what is in the way. `wanted` is asked when nobody else can
    write any more: a file that was just finished is not to be paid for again."""
    connection = connect(engine)
    try:
        in_the_way: Busy | None = None
        if not locks.take(connection, LOCK, company_id):
            in_the_way = "this_one"
        elif not locks.take(connection, LOCK, ANY):
            in_the_way = "another"
        elif not wanted():
            in_the_way = "not_wanted"
        if in_the_way:
            connection.close()
            return in_the_way
        run_id = begin(engine, company_id)
    except BaseException:
        connection.close()
        raise

    def run() -> None:
        # The lock goes with the connection, whatever happens.
        try:
            go_through(engine, settings, asker, company_id, run_id, connection)
        finally:
            connection.close()

    go(run)
    return None


def begin(engine: Engine, company_id: int) -> str:
    with Session(engine) as session, session.begin():
        company = session.get_one(Company, company_id)
        run = last_run(session, company_id)
        if run is None or not can_go_on(session, company, run):
            now = datetime.now(UTC)
            if run:  # `last_run` goes by the time: the clock may have been ahead for the last one
                now = max(now, run.started_at + timedelta(microseconds=1))
            run = FileRun(
                id=uuid.uuid4().hex,
                company_id=company_id,
                prompts=VERSION,
                text_ids=text_ids(session, company),
                steps_done=0,
                started_at=now,
            )
            session.add(run)
        run.state, run.problem, run.ended_at = "running", None, None
        return run.id


def go_through(
    engine: Engine,
    settings: Settings,
    asker: Asker,
    company_id: int,
    run_id: str,
    connection: Connection[DictRow],
) -> None:
    problem: Problem
    try:
        work(
            Analyst(engine, settings, asker, Run("run", run_id), company_id),
            saver(connection),
            run_id,
        )
        return
    except AiError as error:
        problem = error.problem
    except NothingLeft:
        problem = "nothing_left"
    except PartEmpty:
        problem = "part_empty"
    except Exception:
        log.exception("the analyst stopped", extra={"fields": {"run": run_id}})
        problem = "fault"
    with Session(engine) as session, session.begin():
        row = session.get_one(FileRun, run_id)
        row.state, row.problem, row.ended_at = "failed", problem, datetime.now(UTC)


assert set(get_args(AiProblem)) < set(WORDS)
