"""Does the runs, one at a time, step by step. Each step is noted when it ends, so a run that was
stopped goes on with the first step that is open. One company's fault never stops the others.

One thread of the API does this work. A lock in the database holds off a second one, such as the
app from before an update.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from threading import Event, Thread
from typing import Literal

import psycopg
from sqlalchemy import Engine, select
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.orm import Session

from floor.agents import runs
from floor.agents.ideas import runs as idea_runs
from floor.agents.ideas.models import Idea, IdeaRun
from floor.agents.material import texts_of
from floor.agents.models import FileRun
from floor.agents.routes import get_asker
from floor.agents.saved import connect
from floor.agents.scout import work as scout
from floor.agents.scout.news import PRICE
from floor.companies import announcement_reading, news_reading, price_reading, reading, text_reading
from floor.companies.models import Company
from floor.companies.routes import get_announcements, get_company_reports, get_news, get_prices
from floor.core import locks
from floor.core.database import get_engine
from floor.core.settings import Settings, get_settings
from floor.daily.models import FloorRun, FloorStep
from floor.daily.plan import (
    FOR_IDEAS,
    OF_THE_SEC,
    add_ideas,
    failed_lately,
    failed_scouts,
    is_automatic,
    is_due,
    last_due,
    make_daily,
    need_of,
    tries,
    was_asked_for,
)
from floor.llm.ask import Asker, off_because
from floor.llm.problems import AiError
from floor.record import look as record
from floor.record.page import reasons_now
from floor.sources.announcements import Announcements
from floor.sources.company_reports import CompanyReports
from floor.sources.news import News
from floor.sources.prices import Prices

log = logging.getLogger("floor.daily")

LOCK = 20_061_232  # held by whoever does the runs
AWAY = (OperationalError, InterfaceError, psycopg.OperationalError)  # the database
SAME_FOR_ALL = ("refused", "no_contact", "text_refused", "text_no_contact")  # from the SEC
# Not the fault of a company or its report, and nothing was paid. So it is no try, and the other
# files would only meet the same.
NOT_NOW = (
    *("no_key", "bad_key", "key_refused", "month_limit", "console_limit", "no_credit"),
    *("too_many", "unreachable"),
)

Stage = Literal["read", "record", "file", "scout", "idea"]  # in this order
End = Literal["done", "failed", "put_off", "dropped"]
Ended = tuple[End, str | None]
DROPPED: Ended = ("dropped", None)


@dataclass
class Floor:
    """What the work needs. The tests bring their own."""

    engine: Engine
    settings: Settings
    reports: CompanyReports
    announcements: Announcements
    prices: Prices
    news: News
    asker: Callable[[], Asker | None]
    now: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))
    wait: Callable[[float], None] = time.sleep

    def work(self) -> None:
        """Does everything that is waiting or due, and comes back."""
        connection = connect(self.engine)
        try:
            if not locks.take(connection, LOCK, 0):
                return
            while (run_id := self.next_run()) is not None:
                self.go_through(run_id)
        finally:
            connection.close()  # and the lock goes with it

    def next_run(self) -> int | None:
        """An open run first, then a daily one if it is due."""
        with Session(self.engine) as session, session.begin():
            now, automatic = self.now(), is_automatic(session, self.settings)
            opened = session.scalars(
                select(FloorRun)
                .where(FloorRun.ended_at.is_(None))
                .order_by(FloorRun.started_at.nulls_last(), FloorRun.id)
            ).all()
            for run in opened:
                if run.due_at is not None and not automatic:
                    end_early(run, "switched_off", now)
                elif run.due_at is not None and run.due_at < last_due(now, self.settings):
                    # It stopped on an earlier day. The new run reads everything afresh, and a
                    # file that was begun goes on after its last paid step.
                    end_early(run, "overtaken", now)
                else:
                    run.started_at = run.started_at or now
                    return run.id
            session.flush()
            if automatic and is_due(session, self.settings, now):
                run = make_daily(session, self.settings, now)
                run.started_at = now
                return run.id
        return None

    def go_through(self, run_id: int) -> None:
        self.read_all(run_id)
        while (step := self.next_step(run_id, "record")) is not None:
            self.do(run_id, step, self.record)
        while (step := self.next_step(run_id, "file")) is not None:
            self.do(run_id, step, self.file)
        while (step := self.next_step(run_id, "scout")) is not None:
            self.do(run_id, step, self.scout)
        while (step := self.next_step(run_id, "idea")) is not None:
            self.do(run_id, step, self.idea)
        with Session(self.engine) as session, session.begin():
            run = session.get_one(FloorRun, run_id)
            run.ended_at = run.ended_at or self.now()

    def read_all(self, run_id: int) -> None:
        """What did not answer is asked again after a while: a computer that just woke up may not
        be connected yet."""
        for last in [False] * (self.settings.daily_rounds - 1) + [True]:
            after, left = 0, False
            while (step := self.next_step(run_id, "read", after)) is not None:
                after = step
                left = not self.do(run_id, step, self.read, last=last) or left
            if not left:
                return
            self.wait(self.settings.daily_pause_seconds)

    def next_step(self, run_id: int, stage: Stage, after: int = 0) -> int | None:
        """None: nothing is left, or the owner turned the automatic runs off."""
        with Session(self.engine) as session, session.begin():
            run = session.get_one(FloorRun, run_id)
            if run.ended_at is None and run.kind == "daily":
                if not is_automatic(session, self.settings):
                    end_early(run, "switched_off", self.now())
            wanted = [
                step.position
                for step in run.steps
                if step.state == "open" and stage_of(step) == stage and step.position > after
            ]
            return wanted[0] if wanted else None

    def do(
        self, run_id: int, position: int, how: Callable[[int, int], Ended], last: bool = True
    ) -> bool:
        """False: nobody answered, and the step stays open for another round."""
        with Session(self.engine) as session, session.begin():
            step = session.get_one(FloorStep, (run_id, position))
            if step.company is not None and not self.is_read(session, step, step.company):
                step.state, step.ended_at = "dropped", self.now()  # no longer on the list
                return True
            # What these cost is counted from the first start, also when the app stopped since.
            if step.what not in ("file", "scout", "idea") or step.started_at is None:
                step.started_at = self.now()
        try:
            state, note = how(run_id, position)
        except AWAY:
            raise  # nothing can be noted now, so the step stays open
        except Exception:
            log.exception("a step failed", extra={"fields": {"run": run_id, "step": position}})
            state, note = "failed", "fault"
        if not last and note and note.endswith("unreachable"):
            return False
        with Session(self.engine) as session, session.begin():
            step = session.get_one(FloorStep, (run_id, position))
            step.state, step.note, step.ended_at = state, note, self.now()
            fields = {"run": run_id, "step": position, "what": step.what, "note": note}
        log.info("a step ended", extra={"fields": fields})
        return True

    @staticmethod
    def is_read(session: Session, step: FloorStep, company: Company) -> bool:
        """Off the list only what an open idea needs is read."""
        return company.hidden_at is None or (
            step.what in FOR_IDEAS and company in record.still_followed(session)
        )

    # --- Reading, which is free

    def read(self, run_id: int, position: int) -> Ended:
        with Session(self.engine) as session:
            step = session.get_one(FloorStep, (run_id, position))
            company = step.company
            if step.what == "indexes":
                return of_reading(
                    price_reading.refresh_indexes(session, self.prices, self.settings)
                )
            if company is None:
                source = self.prices
                read = source.dollar
                return of_reading(
                    price_reading.refresh(
                        *(session, price_reading.DOLLAR, source.source, read), self.settings
                    )
                )
            if step.what == "prices":
                ticker, prices = company.ticker, self.prices
                return of_reading(
                    price_reading.refresh(
                        *(session, ticker, prices.source, lambda: prices.share(ticker)),
                        self.settings,
                    )
                )
            if step.what == "news":
                return of_reading(news_reading.refresh(session, company, self.news))
            if company.sec_id is None:  # the owner changed the list since the run was made
                return "done", "none"
            if already := earlier(session, run_id, OF_THE_SEC, SAME_FOR_ALL):
                return "put_off", already
            if step.what == "announcements":
                return self.read_announcements(session, company, run_id)
            return self.read_reports(session, company)

    def read_reports(self, session: Session, company: Company) -> Ended:
        """The figures, and the text of a report that is new. As the Refresh button does."""
        before = {one.report_id for one in texts_of(session, company)}
        problem = reading.refresh(session, company, self.reports)
        if problem in SAME_FOR_ALL:
            return "failed", str(problem)
        text_problem = text_reading.refresh(session, company, self.reports)
        if problem or text_problem:
            return "failed", problem or f"text_{text_problem}"
        after = {one.report_id for one in texts_of(session, company)}
        return "done", "new_report" if after - before else "nothing_new"

    def read_announcements(self, session: Session, company: Company, run_id: int) -> Ended:
        """Each reading ends after a while. As long as one brings something, the next goes on."""
        begun = session.get_one(FloorRun, run_id).started_at or self.now()
        while True:
            outcome = announcement_reading.refresh(
                session, company, self.announcements, self.settings, self.now
            )
            if outcome.problem in announcement_reading.SAME_FOR_ALL:
                break
            if outcome.left == 0 or outcome.read == 0:
                break
        # Also what an earlier round of this run brought.
        is_new = announcement_reading.any_since(session, company, begun)
        if outcome.problem:
            # One page that is refused may be that page's fault. If it is not, the next company's
            # first question meets the same, and ends it there.
            what = "" if outcome.of_list else "page_"
            return "failed", f"{'new_' if is_new and what else ''}{what}{outcome.problem}"
        return "done", "new_announcement" if is_new else "nothing_new"

    # --- The record of the ideas, which is free: has one of them ended?

    def record(self, run_id: int, position: int) -> Ended:
        looked = record.look_at_all(self.engine, self.settings, self.now)
        if looked.failed:
            return "failed", "fault"
        return "done", "ideas_ended" if looked.ended else "ideas_checked"

    # --- Writing a file, which costs money

    def file(self, run_id: int, position: int) -> Ended:
        waited = 0.0
        while True:
            with Session(self.engine) as session, session.begin():
                ended = self.without_writing(session, run_id, position)
                if ended:
                    return ended
                company_id = session.get_one(FloorStep, (run_id, position)).company_id
            ask = self.asker()
            if ask is None or company_id is None:  # both were looked at above
                return "put_off", "no_key"

            def go(work: Callable[[], None], number: int = company_id) -> None:
                with Session(self.engine) as session, session.begin():
                    begun = runs.last_run(session, number)
                    session.get_one(FloorStep, (run_id, position)).file_run_id = (
                        begun.id if begun else None
                    )
                work()

            def wanted() -> bool:
                with Session(self.engine) as session, session.begin():
                    return self.without_writing(session, run_id, position) is None

            busy = runs.start(self.engine, self.settings, ask, company_id, go, wanted)
            if busy is None:
                with Session(self.engine) as session:
                    step = session.get_one(FloorStep, (run_id, position))
                    return of_file(session.get_one(FileRun, step.file_run_id))
            if busy == "not_wanted":
                continue  # and the look above says why
            # The owner pressed the button of a company. Its end may even leave nothing to do.
            if waited >= self.settings.daily_wait_minutes * 60:
                return "put_off", "busy"
            waited += self.settings.daily_check_seconds
            self.wait(self.settings.daily_check_seconds)

    def without_writing(self, session: Session, run_id: int, position: int) -> Ended | None:
        """How the step ends when no model is to be asked. None: the file is to be written."""
        step = session.get_one(FloorStep, (run_id, position))
        company = step.company
        if company is None or company.reports == "none":
            return "done", "none"
        begun = session.get(FileRun, step.file_run_id) if step.file_run_id else None
        if begun and begun.ended_at:  # the app stopped before the end was noted here
            return of_file(begun)
        run = session.get_one(FloorRun, run_id)
        # Also while it waited for another file: after "off" nothing more is paid for.
        if run.kind == "daily" and not is_automatic(session, self.settings):
            return DROPPED
        need = need_of(session, company)
        if not need.is_one:
            return "done", need.kind
        if (
            need.kind == "no_file"
            and run.kind == "daily"
            and not was_asked_for(session, company.id)
        ):
            return "done", "no_file"
        if tries(session, company.id, need.reports) >= self.settings.daily_tries:
            return "done", "gave_up"
        if failed_lately(session, self.settings, run, company.id, need.reports, self.now()):
            return "done", "failed_today"
        step.reports = need.reports
        if problem := off_because(self.settings):
            return "put_off", problem
        if already := earlier(session, run_id, ("file",), NOT_NOW):
            return "put_off", already
        return None

    # --- The floor's own ideas, which cost money

    def scout(self, run_id: int, position: int) -> Ended:
        """Is something worth working out? Then the run gets a step for each choice."""
        with Session(self.engine) as session:
            week = scout.week_of(day_of(session.get_one(FloorRun, run_id), self.now()))
        if self.now() >= scout.end_of(week, self.settings):  # this computer slept in between
            return "done", "scout_week_over"
        ended = self.choose(run_id, position, week)
        with Session(self.engine) as session, session.begin():
            add_ideas(session, session.get_one(FloorRun, run_id), self.settings, week)
        return ended

    def choose(self, run_id: int, position: int, week: date) -> Ended:
        with Session(self.engine) as session:
            if failed_scouts(session, week) >= self.settings.scout_tries:
                return "done", "scout_gave_up"
            if already := earlier(session, run_id, ("file",), NOT_NOW):
                return "put_off", already
            open_ideas = record.open_ideas(session)
            reasons = {str(name): count for name, count in reasons_now(session).items()}
            unread = not_read_in(session, run_id)

        def begins(ai_run_id: str) -> None:
            with Session(self.engine) as session, session.begin():
                session.get_one(FloorStep, (run_id, position)).ai_run_id = ai_run_id

        try:
            said = scout.look(
                *(self.engine, self.settings, self.asker, self.now(), week),
                *(open_ideas, reasons, unread, begins),
            )
        except AiError as error:
            return "put_off" if error.problem in NOT_NOW else "failed", error.problem
        return ("put_off", said) if said == "floor_limit" else ("done", f"scout_{said}")

    def idea(self, run_id: int, position: int) -> Ended:
        waited = 0.0
        while True:
            with Session(self.engine) as session:
                if ended := self.without_an_idea(session, run_id, position):
                    return ended
                company_id = session.get_one(FloorStep, (run_id, position)).company_id
            ask = self.asker()
            if ask is None or company_id is None:  # both were looked at above
                return "put_off", "no_key"

            def go(work: Callable[[], None], number: int = company_id) -> None:
                with Session(self.engine) as session, session.begin():
                    begun = idea_runs.last_run(session, number)
                    session.get_one(FloorStep, (run_id, position)).ai_run_id = (
                        begun.id if begun else None
                    )
                work()

            today = self.now().date()
            busy = idea_runs.start(self.engine, self.settings, ask, company_id, today, go)
            if busy is None:
                with Session(self.engine) as session:
                    step = session.get_one(FloorStep, (run_id, position))
                    return of_idea(session, session.get_one(IdeaRun, step.ai_run_id))
            # The owner pressed a button. What comes of it may even leave nothing to do.
            if waited >= self.settings.daily_wait_minutes * 60:
                return "put_off", "busy"
            waited += self.settings.daily_check_seconds
            self.wait(self.settings.daily_check_seconds)

    def without_an_idea(self, session: Session, run_id: int, position: int) -> Ended | None:
        """How the step ends when no model is to be asked. None: the idea is to be worked out."""
        step = session.get_one(FloorStep, (run_id, position))
        run, company, now = session.get_one(FloorRun, run_id), step.company, self.now()
        begun = session.get(IdeaRun, step.ai_run_id) if step.ai_run_id else None
        if begun and begun.ended_at:  # the app stopped before the end was noted here
            return of_idea(session, begun)
        if company is None or not is_automatic(session, self.settings):
            return DROPPED
        week = scout.week_of(day_of(run, now))
        if now >= scout.end_of(week, self.settings):
            return "done", "week_over"
        chosen = [
            look.made_at
            for look, one in scout.picks_of(session, week)
            if one.company_id == company.id
        ]
        last = idea_runs.last_idea(session, company.id)
        if not chosen or (last and last.made_at > max(chosen)):
            return "done", "looked_meanwhile"  # the owner's button was faster
        if problem := off_because(self.settings):
            return "put_off", problem
        if already := earlier(session, run_id, ("file", "scout", "idea"), NOT_NOW):
            return "put_off", already
        if not scout.has_room(session, self.settings, now):
            return "put_off", "floor_limit"
        if idea_runs.why_not(session, company, self.settings, now.date()):
            return "put_off", "not_ready"
        return None


def stage_of(step: FloorStep) -> Stage:
    own: dict[str, Stage] = {"record": "record", "file": "file", "scout": "scout", "idea": "idea"}
    return own.get(step.what, "read")


def of_idea(session: Session, run: IdeaRun) -> Ended:
    if run.state == "done":
        idea = session.scalars(select(Idea).where(Idea.run_id == run.id)).one()
        return "done", f"idea_{idea.outcome}"
    problem = run.problem or "fault"
    if problem in idea_runs.FINAL:  # it was worked out to its end, and a new try costs the same
        return "done", "no_card"
    return "put_off" if problem in NOT_NOW else "failed", problem


def day_of(run: FloorRun, now: datetime) -> date:
    """The day that a run is for. One that was missed is made up on another."""
    return (run.due_at or now).astimezone(UTC).date()


def not_read_in(session: Session, run_id: int) -> dict[int, list[str]]:
    """What this run could not read, for each company."""
    names = {"reports": "reports", "announcements": "announcements", "prices": PRICE}
    found: dict[int, list[str]] = {}
    for step in session.get_one(FloorRun, run_id).steps:
        if step.company_id and step.what in names and step.state in ("failed", "put_off"):
            found.setdefault(step.company_id, []).append(names[step.what])
    return found


def of_reading(problem: str | None) -> Ended:
    return ("failed", problem) if problem else ("done", "read")


def of_file(run: FileRun) -> Ended:
    if run.state == "done":
        return "done", "written"
    problem = run.problem or "fault"
    return "put_off" if problem in NOT_NOW else "failed", problem


def earlier(
    session: Session, run_id: int, what: tuple[str, ...], notes: tuple[str, ...]
) -> str | None:
    """What an earlier step of this run met that this one would only meet again."""
    return session.scalars(
        select(FloorStep.note)
        .where(FloorStep.run_id == run_id, FloorStep.what.in_(what), FloorStep.note.in_(notes))
        .limit(1)
    ).first()


def end_early(run: FloorRun, why: Literal["switched_off", "overtaken"], now: datetime) -> None:
    run.why, run.ended_at = why, now
    for step in run.steps:
        if step.state == "open":
            step.state, step.ended_at = "dropped", now


# --- The thread

nudged = Event()  # something changed, so look at once


def floor() -> Floor:
    engine, settings = get_engine(), get_settings()
    return Floor(
        engine,
        settings,
        get_company_reports(),
        get_announcements(),
        get_prices(),
        get_news(),
        lambda: get_asker(engine, settings),
    )


def keep_going(make: Callable[[], Floor], every_seconds: float, stop: Event) -> None:
    """Looks every minute at the clock, never "in so many hours": while the computer sleeps, no
    time passes for a program, and the clock jumps when it wakes."""
    while not stop.is_set():
        nudged.clear()
        try:
            make().work()
        except AWAY:
            log.warning("the runs wait: the database is not answering")
        except Exception:
            log.exception("the runs stopped, and are tried again")
        nudged.wait(every_seconds)


def in_background() -> Event:
    """Set what it gives to end it. A step that is under way ends with the app."""
    stop = Event()
    every = get_settings().daily_check_seconds
    Thread(target=keep_going, args=(floor, every, stop), name="floor", daemon=True).start()
    return stop
