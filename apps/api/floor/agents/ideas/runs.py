"""Starts a look for an idea, goes on with one that stopped, and says why there can be none."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from psycopg import Connection
from psycopg.rows import DictRow
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from floor.agents.ideas.checking import NothingLeft
from floor.agents.ideas.graph import Floor, NoTest, RejectedAndEmpty, Unchecked, work
from floor.agents.ideas.material import day, newest_file, price_of, published
from floor.agents.ideas.models import Idea, IdeaRun
from floor.agents.ideas.prompts import VERSION
from floor.agents.material import texts_of
from floor.agents.runs import WORDS as FILE_WORDS
from floor.agents.runs import Start, in_background
from floor.agents.saved import connect, saver
from floor.companies.models import Company
from floor.core import locks
from floor.core.settings import Settings
from floor.llm.ask import Asker, off_because
from floor.llm.ledger import Run
from floor.llm.problems import SAID, AiError
from floor.llm.problems import Problem as AiProblem

log = logging.getLogger("floor.agents")

# With a company's id: whoever looks for an idea on it holds this. With 0: whoever looks for any,
# because one is worked out at a time.
LOCK, ANY = 20_061_233, 0
Problem = AiProblem | Literal["nothing_left", "rejected", "no_test", "unchecked", "fault"]
WORDS: dict[str, str] = {
    **{str(name): said for name, said in SAID.items()},
    "nothing_left": "One side of the idea had no fact left after the checks, so there is no card.",
    "rejected": "The challenger rejected the idea, and one side of it had no fact left after the "
    "checks. So there is no card.",
    "no_test": "The idea named nothing that could prove it wrong, or no dated event, in a form "
    "that the app can check, or it changed its time frame. So there is no card.",
    "unchecked": "The fact checker gave too few answers that can be used, so there is no card.",
    "fault": FILE_WORDS["fault"],
}
# After these the same question would only meet the same end, so a new try begins anew.
FINAL = ("run_limit", "nothing_left", "rejected", "no_test", "unchecked", "cut_off")

Busy = Literal["this_one", "another"]
SAID_OF_BUSY: dict[Busy, str] = {
    "this_one": "The floor is looking already.",
    "another": "The floor is working on another company, one at a time. Load this page again in a "
    "few minutes.",
}


def why_not(session: Session, company: Company, settings: Settings, today: date) -> str | None:
    """Why no idea can be looked for now, in words. None: it can."""
    if company.reports == "none":
        return (
            f"{company.name} files no reports with the SEC, the only reports this app can read. "
            "Without them there are no facts for either side."
        )
    file = newest_file(session, company)
    if file is None:
        return "It has no company file yet. The floor works from the file, so write that first."
    if file.checker is None:
        return "Its file was never fact-checked. Write the file again first."
    known = {one.text.report_id for one in file.texts}
    if any(one.report_id not in known for one in texts_of(session, company)):
        return "A newer report is there that its file does not know. Write the file again first."
    if price_of(session, company, settings, today) is None:
        return "There is no price of the last few days. Refresh reads the prices."
    if problem := off_because(settings):
        return SAID[problem]
    return resting(session, company, settings)


def resting(session: Session, company: Company, settings: Settings) -> str | None:
    """A rejected idea is not dressed up again soon, unless there is something new to read."""
    last = last_rejected(session, company.id)
    if last is None:
        return None
    rejected_on, known = last
    until = rejected_on + timedelta(days=settings.idea_rest_days)
    if datetime.now(UTC) >= until or set(published(session, company)) - known:
        return None
    return (
        f"The challenger rejected an idea on {day(rejected_on.date())}, and {company.name} has "
        f"published nothing new since. The floor looks again from {day(until.date())}, or as soon "
        "as there is a new report or announcement."
    )


def last_rejected(session: Session, company_id: int) -> tuple[datetime, set[str]] | None:
    """When, and what was published then. None: the last idea was not rejected. An idea that was
    rejected and then lost its facts has no card, and counts all the same."""
    idea = last_idea(session, company_id)
    run = session.scalars(
        select(IdeaRun)
        .where(IdeaRun.company_id == company_id, IdeaRun.problem == "rejected")
        .order_by(IdeaRun.started_at.desc())
        .limit(1)
    ).first()
    if run and run.ended_at and (idea is None or run.ended_at > idea.made_at):
        return run.ended_at, set(run.made_from.split("; "))
    if idea is None or idea.outcome != "rejected":
        return None
    return idea.made_at, set(idea.published)


def last_idea(session: Session, company_id: int) -> Idea | None:
    return session.scalars(
        select(Idea).where(Idea.company_id == company_id).order_by(Idea.id.desc()).limit(1)
    ).first()


def is_running(session: Session, company_id: int) -> bool:
    """Asks the database who holds the lock. A run whose app has stopped holds none."""
    return locks.is_held(session, LOCK, company_id)


def busy(session: Session, company_id: int) -> Busy | None:
    if is_running(session, company_id):
        return "this_one"
    return "another" if locks.is_held(session, LOCK, ANY) else None


def last_run(session: Session, company_id: int) -> IdeaRun | None:
    return session.scalars(
        select(IdeaRun)
        .where(IdeaRun.company_id == company_id)
        .order_by(IdeaRun.started_at.desc())
        .limit(1)
    ).first()


def made_from(session: Session, company: Company, settings: Settings, today: date) -> str:
    """A run goes on only with the same material and the same price, which it logs."""
    file, price = newest_file(session, company), price_of(session, company, settings, today)
    logged = f"{price.day} {price.value.normalize()}" if price else ""
    return "; ".join(
        [f"file {file.id if file else ''}", f"price {logged}", *published(session, company)]
    )


def can_go_on(
    session: Session, company: Company, run: IdeaRun | None, settings: Settings, today: date
) -> bool:
    return (
        run is not None
        and run.state != "done"
        and run.problem not in FINAL
        and run.prompts == VERSION
        and run.made_from == made_from(session, company, settings, today)
    )


def start(
    engine: Engine,
    settings: Settings,
    asker: Asker,
    company_id: int,
    today: date,
    go: Start = in_background,
) -> Busy | None:
    """None: it was started. Otherwise what is in the way."""
    connection = connect(engine)
    try:
        in_the_way: Busy | None = None
        if not locks.take(connection, LOCK, company_id):
            in_the_way = "this_one"
        elif not locks.take(connection, LOCK, ANY):
            in_the_way = "another"
        if in_the_way:
            connection.close()
            return in_the_way
        run_id = begin(engine, company_id, settings, today)
    except BaseException:
        connection.close()
        raise

    def run() -> None:
        # The lock goes with the connection, whatever happens.
        try:
            go_through(engine, settings, asker, company_id, today, run_id, connection)
        finally:
            connection.close()

    go(run)
    return None


def begin(engine: Engine, company_id: int, settings: Settings, today: date) -> str:
    with Session(engine) as session, session.begin():
        company = session.get_one(Company, company_id)
        run = last_run(session, company_id)
        if run is None or not can_go_on(session, company, run, settings, today):
            now = datetime.now(UTC)
            if run:  # `last_run` goes by the time: the clock may have been ahead for the last one
                now = max(now, run.started_at + timedelta(microseconds=1))
            run = IdeaRun(
                id=uuid.uuid4().hex,
                company_id=company_id,
                prompts=VERSION,
                made_from=made_from(session, company, settings, today),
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
    today: date,
    run_id: str,
    connection: Connection[DictRow],
) -> None:
    problem: Problem
    try:
        work(
            Floor(engine, settings, asker, Run("run", run_id), company_id, today),
            saver(connection),
            run_id,
        )
        return
    except AiError as error:
        problem = error.problem
    except NothingLeft:
        problem = "nothing_left"
    except RejectedAndEmpty:
        problem = "rejected"
    except Unchecked:
        problem = "unchecked"
    except NoTest:
        problem = "no_test"
    except Exception:
        log.exception("the look for an idea stopped", extra={"fields": {"run": run_id}})
        problem = "fault"
    with Session(engine) as session, session.begin():
        row = session.get_one(IdeaRun, run_id)
        row.state, row.problem, row.ended_at = "failed", problem, datetime.now(UTC)
