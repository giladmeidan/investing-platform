"""The floor runs by itself: with a real PostgreSQL, a clock that we set, and played sources."""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Callable, Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from threading import Event
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, func, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from floor.agents import runs
from floor.agents.models import CompanyFile, FileRun
from floor.agents.routes import get_asker, get_start
from floor.agents.saved import connect, make_tables
from floor.app import create_app
from floor.companies.list_file import ListedCompany
from floor.companies.models import Announcement
from floor.companies.models import ReportText as StoredText
from floor.companies.store import shown as shown_in
from floor.companies.store import take_in
from floor.core import locks
from floor.core.database import get_engine, get_session
from floor.core.settings import Settings, get_settings
from floor.daily import work
from floor.daily.models import FloorRun
from floor.daily.page import next_month
from floor.daily.plan import DAY, last_due, make_files
from floor.daily.routes import get_clock, get_nudge
from floor.daily.work import LOCK, Floor
from floor.llm.ask import Asker
from floor.llm.ledger import Ledger, Limits
from floor.llm.models import AiCall
from floor.prepare import migrate
from floor.record.models import IdeaEnd, IdeaResult
from floor.sources.company_reports import Reading, ReportText, SourceError
from floor.sources.news import NewsError, Story
from floor.sources.news_readers import news_reader
from floor.sources.prices import History, Index, PriceError, PriceProblem
from floor.sources.yahoo import prices as prices_of
from tests.llm_answers import claude
from tests.test_announcements_database import Wire, filing
from tests.test_company_file_database import (
    ANNUAL,
    APPLE,
    BEZEQ,
    NEXT_YEAR,
    QUARTER,
    YEAR,
    Player,
    Reports,
    Stopped,
    missing,
    report,
    until_it_stops,
)
from tests.test_record_database import World as RecordWorld

pytestmark = pytest.mark.database

COKE = ListedCompany(name="Coca-Cola", ticker="KO", market="US", sec_id=21344, reports="domestic")
ONE_FILE = 9  # calls for a good one
START = datetime(2026, 12, 20, 9, 30, tzinfo=UTC)
NEW_QUARTER = report("10-Q", date(2026, 8, 1), date(2026, 6, 30))


class Sources(Reports):
    """The SEC for two companies. `broken` holds what goes wrong, by the company's number."""

    def __init__(self) -> None:
        super().__init__()
        self.broken: dict[int, Exception] = {}
        self.read_so_far: list[int] = []
        self.meanwhile: Callable[[], None] = lambda: None

    def read(self, sec_id: int) -> Reading:
        self.read_so_far.append(sec_id)
        self.meanwhile()
        if sec_id in self.broken:
            raise self.broken[sec_id]
        # Each company has reports of its own.
        same = super().read(sec_id)
        reports = tuple(self.own(sec_id, one) for one in same.reports)
        figures = tuple(
            dataclasses.replace(one, report=self.own(sec_id, one.report)) for one in same.figures
        )
        return dataclasses.replace(same, reports=reports, figures=figures)

    @staticmethod
    def own(sec_id: int, one: Any) -> Any:
        return dataclasses.replace(one, number=f"{sec_id}-{one.number}", url=f"{one.url}?{sec_id}")

    def text(self, form: str, url: str) -> ReportText:
        return super().text(form, url.split("?")[0])


class Market:
    """Invented prices and news, and a problem for the tickers that have one."""

    source = "invented"

    def __init__(self) -> None:
        self.problems: dict[str, PriceProblem] = {}
        self.asked: list[str] = []
        self._prices = prices_of(Settings(prices_invented=True))
        self._news = news_reader(Settings(news_invented=True))

    def share(self, ticker: str) -> History:
        self.asked.append(ticker)
        if problem := self.problems.get(ticker):
            raise PriceError(problem, "played")
        return self.short(self._prices.share(ticker))

    def dollar(self) -> History:
        return self.short(self._prices.dollar())

    def index(self, name: Index) -> History:
        if problem := self.problems.get(name):
            raise PriceError(problem, "played")
        return self.short(self._prices.index(name))

    @staticmethod
    def short(history: History) -> History:
        """Five years of prices for each run would only make these tests slow."""
        return dataclasses.replace(history, closes=history.closes[-5:])

    def about(self, ticker: str, name: str) -> tuple[Story, ...]:
        if problem := self.problems.get(f"news {ticker}"):
            raise NewsError(problem, "played")
        return self._news.about(ticker, name)


class World:
    """One computer: its clock, its database, the outside, and the app that runs on it."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.now = START
        self.reports, self.player, self.market = Sources(), Player(), Market()
        self.wire = Wire()
        self.wire.filings = ()
        self.limits = Limits({"run": Decimal(7), "test": Decimal(3)}, Decimal("0.50"))
        # The floor's own search for ideas has its own tests.
        self.settings = Settings(anthropic_api_key=SecretStr("key"), scout_ideas=0)
        self.pauses: list[float] = []
        self.while_waiting: Callable[[], None] = lambda: None
        self.nudges = 0

    def tick(self) -> datetime:
        """No two moments are the same."""
        self.now += timedelta(milliseconds=1)
        return self.now

    def asker(self) -> Asker:
        ledger = Ledger(self.engine, self.limits, self.tick)
        return Asker(claude(self.player.network), ledger, Decimal("0.02"))

    def wait(self, seconds: float) -> None:
        self.pauses.append(seconds)
        self.while_waiting()

    @property
    def floor(self) -> Floor:
        """A new one each time, as after a start of the app."""
        return Floor(
            *(self.engine, self.settings, self.reports, self.wire, self.market, self.market),
            *(self.asker, self.tick, self.wait),
        )

    def wake(self, days: int = 0) -> None:
        self.now += days * DAY
        self.floor.work()

    @property
    def paid(self) -> int:
        return len(self.player.network.paid)

    def new_report(self) -> None:
        """Both companies file one."""
        self.reports.texts[NEW_QUARTER.url] = self.reports.texts[QUARTER.url]
        self.reports.reports = (NEW_QUARTER, QUARTER, YEAR)


@pytest.fixture
def world(engine: Engine) -> World:
    migrate(engine)
    make_tables(engine)
    with Session(engine) as session, session.begin():
        take_in(session, [APPLE, COKE, BEZEQ])
    return World(engine)


@pytest.fixture
def client(world: World) -> Iterator[TestClient]:
    app = create_app()

    def one_session() -> Iterator[Session]:
        with Session(world.engine) as one:
            yield one

    def nudge() -> None:
        world.nudges += 1

    app.dependency_overrides[get_session] = one_session
    app.dependency_overrides[get_engine] = lambda: world.engine
    app.dependency_overrides[get_settings] = lambda: world.settings
    app.dependency_overrides[get_clock] = lambda: world.now
    app.dependency_overrides[get_nudge] = lambda: nudge
    app.dependency_overrides[get_asker] = world.asker
    app.dependency_overrides[get_start] = lambda: until_it_stops
    with TestClient(app, base_url="http://localhost") as one:
        yield one


def ask(client: TestClient, method: str, path: str) -> Any:
    answer = client.request(method, path)
    assert answer.status_code == 200, answer.text
    return answer.json()


def page(client: TestClient) -> Any:
    return ask(client, "GET", "/floor")


def said(run: Any, ticker: str | None, what: str) -> tuple[str, str]:
    [step] = [one for one in run["steps"] if (one["ticker"], one["what"]) == (ticker, what)]
    return step["state"], step["said"]


def write_files(client: TestClient, world: World) -> None:
    assert ask(client, "POST", "/floor/files?highest=1.00") == {"why_not": None}
    world.wake()


def clock_was_ahead(world: World) -> None:
    """As if it had been, by 30 days, while the files so far were written."""
    with Session(world.engine) as session, session.begin():
        for run in session.scalars(select(FileRun)):
            run.started_at += 30 * DAY
        for file in session.scalars(select(CompanyFile)):
            file.made_at += 30 * DAY


@pytest.fixture
def with_files(client: TestClient, world: World) -> TestClient:
    """The daily run was there, and the owner had both files written."""
    world.wake()
    write_files(client, world)
    assert world.paid == 2 * ONE_FILE
    return client


# --- 1. When


@pytest.mark.parametrize(
    ("now", "due"),
    [
        (datetime(2026, 12, 20, 4, 0, tzinfo=UTC), datetime(2026, 12, 20, 4, tzinfo=UTC)),
        (datetime(2026, 12, 20, 3, 59, tzinfo=UTC), datetime(2026, 12, 19, 4, tzinfo=UTC)),
        (datetime(2027, 1, 1, 1, 0, tzinfo=UTC), datetime(2026, 12, 31, 4, tzinfo=UTC)),
    ],
)
def test_a_run_is_due_once_a_day_at_its_hour(now: datetime, due: datetime) -> None:
    assert last_due(now, Settings()) == due


def test_missed_days_are_made_up_by_one_run(client: TestClient, world: World) -> None:
    world.wake()
    world.wake()  # the same day
    assert len(page(client)["runs"]) == 1
    world.wake(days=4)
    world.wake()
    shown = page(client)
    assert [one["missed"] for one in shown["runs"]] == [3, 0]
    assert shown["runs"][0]["due_at"] == "2026-12-24T04:00:00Z"
    assert (shown["next_at"], shown["due_now"]) == ("2026-12-25T04:00:00Z", False)
    world.now = datetime(2026, 12, 25, 4, tzinfo=UTC)
    assert page(client)["due_now"]


def test_a_clock_that_was_wrong_holds_up_no_later_run(client: TestClient, world: World) -> None:
    world.now += timedelta(days=365)
    world.wake()
    world.now = START
    world.wake()
    world.wake(days=1)
    assert [one["missed"] for one in page(client)["runs"]] == [0, 0, 0]


def test_another_hour_makes_no_odd_number_of_missed_days(client: TestClient, world: World) -> None:
    world.wake()
    world.settings = world.settings.model_copy(update={"daily_hour_utc": 0})
    world.wake(days=1)
    assert [one["missed"] for one in page(client)["runs"]] == [0, 0]


def test_the_database_refuses_a_second_run_for_a_day(world: World) -> None:
    world.wake()
    with Session(world.engine) as session:
        due = session.scalars(select(FloorRun.due_at)).one()
        session.add(FloorRun(kind="daily", due_at=due, missed=0, made_at=world.now))
        with pytest.raises(IntegrityError):
            session.flush()


# --- 2. Never two at once


def test_a_second_app_does_nothing_while_the_first_works(client: TestClient, world: World) -> None:
    with connect(world.engine) as first:
        assert locks.take(first, LOCK, 0)
        world.wake()
        assert page(client)["runs"] == [] and world.reports.read_so_far == []
    world.wake()
    assert len(page(client)["runs"]) == 1


def test_files_asked_for_in_the_middle_of_a_run_come_after_it(
    client: TestClient, world: World
) -> None:
    world.wake()
    seen = []

    def press() -> None:
        world.reports.meanwhile = lambda: None
        assert ask(client, "POST", "/floor/files?highest=1.00") == {"why_not": None}
        assert ask(client, "POST", "/floor/files?highest=1.00")["why_not"] is not None  # twice
        seen.append([one["state"] for one in page(client)["runs"]])

    world.reports.meanwhile = press
    world.wake(days=1)
    assert seen == [["waiting", "running", "done"]]
    files, daily, _ = page(client)["runs"]
    assert (files["kind"], files["state"], daily["kind"]) == ("files", "done", "daily")
    # The daily run leaves the first files to the run that was asked for, so none is paid twice.
    assert said(daily, "AAPL", "file")[1].startswith("none yet")
    assert said(files, "AAPL", "file") == ("done", "written")
    assert world.paid == 2 * ONE_FILE


def test_a_file_that_failed_is_not_tried_again_by_a_run_asked_for_meanwhile(
    with_files: TestClient, world: World
) -> None:
    world.new_report()
    paid = world.paid
    world.player.written = dict.fromkeys(world.player.written, [])
    done = False

    def press() -> None:
        nonlocal done
        if not done and world.reports.read_so_far[-1] == COKE.sec_id:
            done = True
            # Apple's new report is there by now, and its file is behind.
            assert ask(with_files, "POST", "/floor/files?highest=1.00") == {"why_not": None}

    world.reports.meanwhile = press
    world.wake(days=1)
    files, daily, *_ = page(with_files)["runs"]
    assert (files["kind"], said(daily, "AAPL", "file")[0]) == ("files", "failed")
    assert said(files, "AAPL", "file")[1].startswith("it failed not long ago")
    once = world.paid - paid
    world.wake(days=1)  # the next day it is tried again
    assert world.paid - paid == 2 * once


def test_a_file_finished_at_the_last_moment_is_not_paid_for_again(
    client: TestClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.wake()
    ask(client, "POST", "/floor/files?highest=1.00")
    real: Any = runs.start

    def start(*given: Any) -> Any:
        """Between the look and the lock, the owner's own run of this company ends."""
        monkeypatch.setattr(runs, "start", real)
        assert real(*given[:4], until_it_stops) is None
        return real(*given)

    monkeypatch.setattr(runs, "start", start)
    world.wake()
    assert said(page(client)["runs"][0], "AAPL", "file")[0] == "done"
    assert world.paid == 2 * ONE_FILE
    assert len(ask(client, "GET", "/companies/AAPL/file")["versions"]) == 1


def test_the_button_of_a_company_waits_for_no_run_and_starts_none_beside_it(
    client: TestClient, world: World
) -> None:
    world.wake()
    answers = []
    real = world.player.network.answer

    def answer(request: httpx2.Request) -> httpx2.Response:
        if world.paid == 1:  # Apple's file is being written
            answers.append(ask(client, "POST", "/companies/KO/file"))
            answers.append(ask(client, "POST", "/companies/AAPL/file"))
            answers.append(ask(client, "GET", "/companies/KO/file"))
        assert callable(real)
        return real(request)

    world.player.network.answer = answer
    write_files(client, world)
    other, same, shown = answers
    assert not other["started"] and other["why_not"].startswith("Another company's file is being")
    assert not same["started"] and same["why_not"] == "It is being written already."
    assert shown["why_not"] == other["why_not"]
    assert ask(client, "GET", "/companies/KO/file")["why_not"] is None
    assert world.paid == 2 * ONE_FILE


def test_a_run_waits_for_the_file_that_the_owner_has_written(
    client: TestClient, world: World
) -> None:
    world.wake()
    ask(client, "POST", "/floor/files?highest=1.00")
    owners = connect(world.engine)
    assert locks.take(owners, runs.LOCK, runs.ANY)
    world.while_waiting = owners.close
    world.wake()
    assert world.pauses == [60]
    assert said(page(client)["runs"][0], "AAPL", "file") == ("done", "written")

    world.new_report()
    owners = connect(world.engine)
    assert locks.take(owners, runs.LOCK, runs.ANY)
    world.while_waiting = lambda: None
    world.wake(days=1)
    owners.close()
    state, words = said(page(client)["runs"][0], "AAPL", "file")
    assert state == "put_off" and "waited too long" in words
    world.wake(days=1)
    assert said(page(client)["runs"][0], "AAPL", "file") == ("done", "written")


# --- 3. Stopped in the middle


@pytest.mark.parametrize("stop_at", [1, 5, ONE_FILE, ONE_FILE + 2])
def test_a_stopped_run_goes_on_and_pays_no_finished_step_again(
    client: TestClient, world: World, stop_at: int
) -> None:
    world.wake()
    ask(client, "POST", "/floor/files?highest=1.00")
    world.player.stop_at = stop_at
    with pytest.raises(Stopped):
        world.wake()
    assert page(client)["runs"][0]["state"] == "interrupted"
    world.player.stop_at = None
    world.wake()
    run = page(client)["runs"][0]
    assert run["state"] == "done"
    assert {said(run, one, "file") for one in ("AAPL", "KO")} == {("done", "written")}
    # Only the question that was under way was put twice.
    assert world.paid == 2 * ONE_FILE + 1
    with Session(world.engine) as session:
        assert session.scalar(select(func.count(FileRun.id))) == 2
        everything = session.scalar(select(func.sum(AiCall.cost)))
    assert Decimal(run["cost"]) == everything


def test_reading_goes_on_with_the_first_step_that_is_open(client: TestClient, world: World) -> None:
    def stop() -> None:
        if world.reports.read_so_far == [APPLE.sec_id, COKE.sec_id]:
            raise Stopped

    world.reports.meanwhile = stop
    with pytest.raises(Stopped):
        world.wake()
    world.reports.meanwhile = lambda: None
    world.wake()
    assert world.reports.read_so_far == [APPLE.sec_id, COKE.sec_id, COKE.sec_id]
    assert world.market.asked == ["AAPL", "KO", "BEZQ.TA"]
    [run] = page(client)["runs"]
    assert run["state"] == "done"


def test_an_end_that_was_not_noted_is_not_paid_for_again(
    client: TestClient, world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The app stops after the file is stored, and before the step is noted."""
    world.wake()
    ask(client, "POST", "/floor/files?highest=1.00")

    def stopped(run: FileRun) -> Any:
        raise Stopped

    with monkeypatch.context() as patch, pytest.raises(Stopped):
        patch.setattr(work, "of_file", stopped)
        world.wake()
    world.wake()
    run = page(client)["runs"][0]
    assert said(run, "AAPL", "file") == ("done", "written")
    assert world.paid == 2 * ONE_FILE


def test_a_run_from_an_earlier_day_makes_room_and_its_file_goes_on(
    with_files: TestClient, world: World
) -> None:
    world.new_report()
    paid = world.paid
    world.player.stop_at = paid + 3
    with pytest.raises(Stopped):
        world.wake(days=1)
    world.player.stop_at = None
    world.wake(days=2)
    new, old, *_ = page(with_files)["runs"]
    assert (old["state"], new["state"], new["missed"]) == ("overtaken", "done", 1)
    assert said(old, "KO", "file") == ("dropped", "not done")
    assert said(new, "AAPL", "file") == ("done", "written")
    assert world.paid == paid + 2 * ONE_FILE + 1
    # Each call counts in the run that made it.
    assert Decimal(old["cost"]) > 0
    with Session(world.engine) as session:
        everything = session.scalar(select(func.sum(AiCall.cost)))
    assert sum(Decimal(one["cost"]) for one in page(with_files)["runs"]) == everything


# --- 4. Nothing new costs nothing


def test_without_a_new_report_no_model_is_asked(with_files: TestClient, world: World) -> None:
    def calls() -> int | None:
        with Session(world.engine) as session:
            return session.scalar(select(func.count(AiCall.id)))

    before = calls()
    world.wake(days=1)
    run = page(with_files)["runs"][0]
    assert said(run, "AAPL", "reports") == ("done", "no new one")
    assert said(run, "AAPL", "file") == ("done", "no new report, so it stays as it is")
    assert Decimal(run["cost"]) == 0

    # New rules for reading give the same report a new text. That is no new report.
    with Session(world.engine) as session, session.begin():
        for one in session.scalars(select(StoredText)).all():
            one.rules -= 1
    world.wake(days=1)
    with Session(world.engine) as session:
        assert len(session.scalars(select(StoredText)).all()) == 8
    assert calls() == before


def test_a_new_report_has_the_file_written_again_once(with_files: TestClient, world: World) -> None:
    world.new_report()
    world.wake(days=1)
    run = page(with_files)["runs"][0]
    assert said(run, "KO", "reports") == ("done", "a new one was read")
    assert said(run, "KO", "file") == ("done", "written")
    assert (run["new_reports"], run["written"], run["failed"]) == (["AAPL", "KO"],) * 2 + (0,)
    assert world.paid == 4 * ONE_FILE
    world.wake(days=1)
    assert world.paid == 4 * ONE_FILE
    assert len(ask(with_files, "GET", "/companies/KO/file")["versions"]) == 2


def test_a_new_report_without_a_part_that_was_found_is_not_paid_for(
    with_files: TestClient, world: World
) -> None:
    nothing = tuple(missing(one) for one in ("business", "risks", "management"))
    world.reports.texts[NEXT_YEAR.url] = dataclasses.replace(ANNUAL, parts=nothing)
    world.reports.reports = (NEXT_YEAR, QUARTER, YEAR)
    paid = world.paid
    world.wake(days=1)
    state, words = said(page(with_files)["runs"][0], "AAPL", "file")
    assert state == "done" and words.startswith("not written, because no main part was found")
    assert world.paid == paid


# --- 5. One company's problem


def test_one_company_never_stops_the_others(with_files: TestClient, world: World) -> None:
    world.new_report()
    world.reports.broken = {320193: RuntimeError("a mistake in our code")}
    world.market.problems = {"AAPL": "odd", "news BEZQ.TA": "refused"}
    world.wake(days=1)
    run = page(with_files)["runs"][0]
    assert run["state"] == "done"
    assert said(run, "AAPL", "reports")[0] == "failed"
    assert "logs of the API" in said(run, "AAPL", "reports")[1]
    assert said(run, "AAPL", "prices") == ("failed", "Yahoo's answer could not be used")
    assert said(run, "BEZQ.TA", "news") == ("failed", "Yahoo refused")
    for what in ("reports", "prices", "news", "file"):
        assert said(run, "KO", what)[0] == "done"
    world.reports.broken, world.market.problems = {}, {}
    world.wake(days=1)
    run = page(with_files)["runs"][0]
    assert {step["state"] for step in run["steps"]} == {"done"}
    assert said(run, "AAPL", "file") == ("done", "written")


def test_a_file_that_fails_is_tried_on_three_days_for_one_report(
    with_files: TestClient, world: World
) -> None:
    good = world.player.written
    world.new_report()
    world.player.written = {**good, "risks": []} | {"business": [], "earning": [], "changes": []}
    paid = [world.paid]
    for _ in range(5):
        world.wake(days=1)
        paid.append(world.paid)
    each = [after - before for before, after in zip(paid, paid[1:], strict=False)]
    assert each[0] > 0 and each == [each[0]] * 3 + [0, 0]
    shown = page(with_files)
    assert said(shown["runs"][0], "AAPL", "file")[1].startswith("not tried again")
    assert said(shown["runs"][2], "AAPL", "file")[0] == "failed"
    assert shown["offer"]["tickers"] == []

    world.player.written = good
    another = report("10-Q", date(2026, 11, 1), date(2026, 9, 30))
    world.reports.texts[another.url] = world.reports.texts[QUARTER.url]
    world.reports.reports = (another, *world.reports.reports)
    world.wake(days=1)
    assert said(page(with_files)["runs"][0], "AAPL", "file") == ("done", "written")


def test_a_first_file_that_failed_is_tried_again_the_next_day(
    client: TestClient, world: World
) -> None:
    world.wake()
    good, world.player.written = world.player.written, dict.fromkeys(world.player.written, [])
    write_files(client, world)
    assert said(page(client)["runs"][0], "KO", "file")[0] == "failed"
    world.player.written = good
    world.wake(days=1)
    assert said(page(client)["runs"][0], "KO", "file") == ("done", "written")


def test_a_file_that_failed_just_before_the_hour_waits_for_the_next_day(
    client: TestClient, world: World
) -> None:
    world.wake()
    good, world.player.written = world.player.written, dict.fromkeys(world.player.written, [])
    world.now = datetime(2026, 12, 21, 3, 55, tzinfo=UTC)
    write_files(client, world)
    paid = world.paid
    world.player.written = good
    world.now = datetime(2026, 12, 21, 4, tzinfo=UTC)
    world.wake()
    daily, files, _ = page(client)["runs"]
    assert (daily["kind"], said(files, "KO", "file")[0]) == ("daily", "failed")
    assert said(daily, "KO", "file")[1].startswith("it failed not long ago")
    assert world.paid == paid
    world.wake(days=1)
    assert said(page(client)["runs"][0], "KO", "file") == ("done", "written")


def test_a_clock_that_was_ahead_has_no_file_written_twice(
    with_files: TestClient, world: World
) -> None:
    clock_was_ahead(world)
    world.new_report()
    paid = [world.paid]
    for _ in range(4):
        world.wake(days=1)
        paid.append(world.paid)
    each = [after - before for before, after in zip(paid, paid[1:], strict=False)]
    assert each == [2 * ONE_FILE, 0, 0, 0]
    # The company's page shows the one that was written last.
    shown = ask(with_files, "GET", "/companies/AAPL/file")
    numbers = [one["id"] for one in shown["versions"]]
    assert len(numbers) == 2 and numbers == sorted(numbers, reverse=True)


def test_a_clock_that_was_ahead_hides_no_failure(with_files: TestClient, world: World) -> None:
    clock_was_ahead(world)
    world.new_report()
    world.player.written = dict.fromkeys(world.player.written, [])
    paid = [world.paid]
    for _ in range(4):
        world.wake(days=1)
        paid.append(world.paid)
    assert said(page(with_files)["runs"][1], "AAPL", "file")[0] == "failed"
    each = [after - before for before, after in zip(paid, paid[1:], strict=False)]
    assert each[0] > 0 and each == [each[0]] * 3 + [0]


def test_a_failure_from_a_clock_that_was_ahead_holds_up_no_later_try(
    with_files: TestClient, world: World
) -> None:
    good = world.player.written
    world.new_report()
    world.player.written = dict.fromkeys(good, [])
    world.wake(days=30)
    assert said(page(with_files)["runs"][0], "AAPL", "file")[0] == "failed"
    world.player.written = good
    world.now = START
    paid = world.paid
    world.wake(days=1)
    assert world.paid == paid + 2 * ONE_FILE


def test_a_clock_that_was_ahead_makes_no_stopped_file_begin_anew(
    with_files: TestClient, world: World
) -> None:
    clock_was_ahead(world)
    world.new_report()
    paid, world.player.stop_at = world.paid, world.paid + 3
    with pytest.raises(Stopped):
        world.wake(days=1)
    world.player.stop_at = None
    world.wake()
    # Only the question that was under way was put twice.
    assert world.paid == paid + 2 * ONE_FILE + 1


def test_the_sec_is_not_asked_again_after_it_refused(client: TestClient, world: World) -> None:
    world.reports.broken = {320193: SourceError("refused", "played")}
    world.wake()
    [run] = page(client)["runs"]
    assert said(run, "AAPL", "reports") == ("failed", "the SEC refused")
    assert said(run, "KO", "reports") == (
        "put_off",
        "not asked, because before that the SEC refused",
    )
    assert said(run, "KO", "prices") == ("done", "updated")
    assert world.reports.read_so_far == [320193]


def test_a_computer_that_is_not_connected_yet_asks_again(client: TestClient, world: World) -> None:
    away = SourceError("unreachable", "played")
    world.reports.broken = {320193: away, 21344: away}
    world.market.problems = {"KO": "unreachable", "AAPL": "odd"}

    def connected() -> None:
        world.reports.broken = {21344: away}

    world.while_waiting = connected
    world.wake()
    [run] = page(client)["runs"]
    assert said(run, "AAPL", "reports") == ("done", "a new one was read")
    assert said(run, "KO", "reports") == ("failed", "the SEC did not answer in time")
    assert world.pauses == [120, 120]
    assert world.reports.read_so_far == [320193, 21344, 320193, 21344, 21344]
    # Another problem is no reason to ask again, and what worked is not read twice.
    assert world.market.asked == ["AAPL", "KO", "BEZQ.TA", "KO", "KO"]


def test_a_company_that_left_the_list_is_dropped(client: TestClient, world: World) -> None:
    def leave() -> None:
        with Session(world.engine) as session, session.begin():
            take_in(session, [APPLE, BEZEQ])

    world.reports.meanwhile = leave
    world.wake()
    [run] = page(client)["runs"]
    assert run["state"] == "done"
    assert said(run, "KO", "reports") == ("dropped", "not done")
    assert world.reports.read_so_far == [320193]


# --- 6. The month's money


def test_without_money_reading_goes_on_and_files_wait_for_the_new_month(
    with_files: TestClient, world: World
) -> None:
    world.new_report()
    paid, reading = world.paid, len(world.reports.read_so_far)
    world.limits = dataclasses.replace(world.limits, month={"run": Decimal("0.0001")})
    world.wake(days=1)
    world.wake(days=1)
    shown = page(with_files)
    run = shown["runs"][0]
    assert world.paid == paid
    assert len(world.reports.read_so_far) == reading + 4
    assert said(run, "AAPL", "prices") == ("done", "updated")
    state, words = said(run, "AAPL", "file")
    assert state == "put_off" and words.startswith("This month's limit leaves no room")
    assert said(run, "KO", "file") == (state, words)
    assert shown["waits"] == {
        "tickers": ["AAPL", "KO"],
        "why": words,
        "until": "2027-01-01T04:00:00Z",
    }
    # The button would only make an empty run, unless the owner has raised the limit.
    assert shown["offer"]["why_not"] is None
    limit = world.settings
    world.settings = limit.model_copy(update={"ai_month_usd": Decimal("0.05")})
    few = page(with_files)["offer"]["why_not"]
    assert few == "What is left of this month's limit is too little for them."
    assert ask(with_files, "POST", "/floor/files?highest=1.00") == {"why_not": few}
    world.settings = limit

    # Only the first of them asked the ledger, once a run.
    with Session(world.engine) as session:
        stopped = select(func.count(AiCall.id)).where(AiCall.state == "stopped")
        assert session.scalar(stopped) == 2

    # Being put off is no failed try, however long it takes.
    world.limits = dataclasses.replace(world.limits, month={"run": Decimal(7)})
    world.now = datetime(2027, 1, 1, 3, 0, tzinfo=UTC)
    assert page(with_files)["waits"] is None
    world.now = datetime(2027, 1, 1, 4, 0, tzinfo=UTC)
    world.wake()
    assert said(page(with_files)["runs"][0], "KO", "file") == ("done", "written")
    assert world.paid == paid + 2 * ONE_FILE


def test_the_months_after_december_and_a_short_one() -> None:
    assert next_month(datetime(2026, 12, 31, 23, tzinfo=UTC)) == datetime(2027, 1, 1, tzinfo=UTC)
    assert next_month(datetime(2027, 1, 31, tzinfo=UTC)) == datetime(2027, 2, 1, tzinfo=UTC)


def test_with_ai_off_everything_else_goes_on(client: TestClient, world: World) -> None:
    world.settings = Settings(anthropic_api_key=SecretStr(""))
    world.wake()
    shown = page(client)
    assert said(shown["runs"][0], "KO", "reports") == ("done", "a new one was read")
    assert shown["offer"]["why_not"] == "AI is off, because there is no key."
    assert ask(client, "POST", "/floor/files?highest=9")["why_not"] == shown["offer"]["why_not"]
    with Session(world.engine) as session, session.begin():
        make_files(session, list(shown_in(session)), world.now)
    world.wake()
    assert page(client)["waits"]["why"] == "AI is off, because there is no key."
    assert world.paid == 0


# --- 7. The switch


def test_the_switch_stays_off_after_a_restart(client: TestClient, world: World) -> None:
    assert page(client)["automatic"] and page(client)["due_now"]
    ask(client, "POST", "/floor/automatic?on=false")
    for _ in range(3):
        world.wake(days=1)
    shown = page(client)
    assert (shown["automatic"], shown["next_at"], shown["due_now"]) == (False, None, False)
    assert shown["runs"] == [] and world.reports.read_so_far == []
    ask(client, "POST", "/floor/automatic?on=true")
    assert world.nudges == 2
    world.wake()
    assert len(page(client)["runs"]) == 1


def test_the_switch_ends_a_run_after_the_step_it_is_at(client: TestClient, world: World) -> None:
    world.reports.meanwhile = lambda: ask(client, "POST", "/floor/automatic?on=false") and None
    world.wake()
    [run] = page(client)["runs"]
    assert run["state"] == "switched_off"
    assert said(run, "AAPL", "reports")[0] == "done"
    assert said(run, "AAPL", "prices") == ("dropped", "not done")


def test_the_switch_stops_a_file_that_still_waits(with_files: TestClient, world: World) -> None:
    world.new_report()
    paid = world.paid
    owners = connect(world.engine)
    assert locks.take(owners, runs.LOCK, runs.ANY)

    def off() -> None:
        ask(with_files, "POST", "/floor/automatic?on=false")
        owners.close()

    world.while_waiting = off
    world.wake(days=1)
    run = page(with_files)["runs"][0]
    assert run["state"] == "switched_off"
    assert said(run, "AAPL", "file") == ("dropped", "not done")
    assert world.paid == paid


def test_the_switch_does_not_stop_the_files_that_the_owner_asked_for(
    client: TestClient, world: World
) -> None:
    world.wake()
    ask(client, "POST", "/floor/automatic?on=false")
    write_files(client, world)
    assert world.paid == 2 * ONE_FILE


# --- 8. The first files


def test_no_first_file_is_written_before_the_owner_asked(client: TestClient, world: World) -> None:
    world.wake()
    world.wake(days=1)
    assert world.paid == 0
    shown = page(client)
    assert said(shown["runs"][0], "AAPL", "file") == (
        "done",
        "none yet, and a first one is written only when you ask for it",
    )
    offer = shown["offer"]
    assert (offer["tickers"], Decimal(offer["highest"])) == (["AAPL", "KO"], Decimal(1))
    assert (Decimal(offer["one_file"]), Decimal(offer["left"])) == (Decimal("0.50"), Decimal(7))

    # A press that saw a lower cost than it is now starts nothing.
    assert "highest cost" in ask(client, "POST", "/floor/files?highest=0.50")["why_not"]
    assert client.post("/floor/files").status_code == 422
    assert len(page(client)["runs"]) == 2
    write_files(client, world)
    assert world.paid == 2 * ONE_FILE
    assert page(client)["offer"]["tickers"] == []
    assert ask(client, "POST", "/floor/files?highest=1")["why_not"] == "There is no file to write."
    with Session(world.engine) as session:
        assert session.scalar(select(func.count(CompanyFile.id))) == 2


def test_the_page_says_whose_calls_they_are(with_files: TestClient, world: World) -> None:
    calls = ask(with_files, "GET", "/activity")["runs"]
    files = page(with_files)["files"]
    assert [one["run_id"] for one in calls] == [one["run_id"] for one in files]
    assert [one["ticker"] for one in files] == ["KO", "AAPL"]
    assert [len(one["calls"]) for one in calls] == [ONE_FILE, ONE_FILE]


# --- The thread


def test_the_thread_goes_on_after_a_fault(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING)
    stop = Event()
    ends = [OperationalError("", {}, Exception()), ValueError("odd"), None]

    class Broken:
        def work(self) -> None:
            end = ends.pop(0)
            if end:
                raise end
            stop.set()

    work.keep_going(lambda: Broken(), 0.001, stop)  # type: ignore[arg-type,return-value]
    assert ends == []
    assert [one.message for one in caplog.records] == [
        "the runs wait: the database is not answering",
        "the runs stopped, and are tried again",
    ]


# --- Announcements


def test_the_daily_run_reads_new_announcements_to_the_last_one(
    client: TestClient, world: World
) -> None:
    world.wire.filings = tuple(filing(date(2026, 12, day)) for day in (1, 2, 3))
    world.settings = world.settings.model_copy(update={"announcement_seconds": 0})  # one a time
    world.wake()
    run = page(client)["runs"][0]
    assert said(run, "AAPL", "announcements") == ("done", "new ones were read")
    assert run["announced"] == ["AAPL", "KO"]
    assert len(world.wire.asked) == 6
    world.wake(days=1)
    run = page(client)["runs"][0]
    assert said(run, "AAPL", "announcements") == ("done", "no new one")
    assert (run["announced"], len(world.wire.asked), world.paid) == ([], 6, 0)


def test_an_announcement_that_did_not_come_is_asked_for_in_the_next_round(
    client: TestClient, world: World
) -> None:
    first, second = filing(date(2026, 12, 2)), filing(date(2026, 12, 1))
    world.wire.filings = (first, second)
    world.wire.pages[second.number] = "unreachable"
    world.while_waiting = lambda: world.wire.pages.clear()
    world.wake()
    run = page(client)["runs"][0]
    assert said(run, "AAPL", "announcements") == ("done", "new ones were read")


def test_what_an_earlier_round_brought_is_still_new(client: TestClient, world: World) -> None:
    only, odd = filing(date(2026, 12, 2)), filing(date(2026, 12, 1))
    world.wire.filings = (only, odd)
    world.wire.pages[odd.number] = "unreachable"

    def withdrawn() -> None:
        with Session(world.engine) as session, session.begin():
            for row in session.scalars(select(Announcement).where(Announcement.tries == 0)):
                row.tries = 99  # as if given up meanwhile

    world.while_waiting = withdrawn
    world.wake()
    assert page(client)["runs"][0]["announced"] == ["AAPL", "KO"]


def test_after_a_refusal_the_sec_is_asked_for_nothing_more(
    client: TestClient, world: World
) -> None:
    world.wire.problem = "refused"
    world.wake()
    run = page(client)["runs"][0]
    assert said(run, "AAPL", "announcements") == ("failed", "the SEC refused")
    for what in ("reports", "announcements"):
        assert said(run, "KO", what) == (
            "put_off",
            "not asked, because before that the SEC refused",
        )
    assert said(run, "KO", "news")[0] == "done"
    assert len(world.wire.since) == 1


def test_one_page_that_is_refused_stops_no_other_company(client: TestClient, world: World) -> None:
    good, bad = filing(date(2026, 12, 2)), filing(date(2026, 12, 1))
    world.wire.filings = (good, bad)
    world.wire.pages[bad.number] = "refused"
    world.wake()
    run = page(client)["runs"][0]
    told = ("failed", "new ones were read, but not all: the SEC refused")
    assert said(run, "AAPL", "announcements") == said(run, "KO", "announcements") == told
    assert said(run, "KO", "reports")[0] == "done"
    assert run["announced"] == ["AAPL", "KO"]
    world.wake(days=1)
    run = page(client)["runs"][0]
    assert said(run, "KO", "announcements") == ("failed", "one could not be read: the SEC refused")
    assert run["announced"] == []


# --- 8. The ideas


def test_the_ideas_are_looked_at_after_the_prices_and_before_the_files(
    client: TestClient, world: World
) -> None:
    world.wake()
    [run] = page(client)["runs"]
    whats = [step["what"] for step in run["steps"]]
    assert max(whats.index("prices"), whats.index("news")) < whats.index("record")
    assert whats.index("record") < whats.index("file")
    assert said(run, None, "record") == ("done", "looked at, and none ended")


def test_a_company_off_the_list_is_read_as_long_as_it_has_an_open_idea(
    client: TestClient, world: World
) -> None:
    ideas = RecordWorld(world.engine)
    idea = ideas.log()
    world.wake()
    with Session(world.engine) as session, session.begin():
        take_in(session, [COKE])
    world.wake(days=1)
    run = page(client)["runs"][0]
    assert [step["what"] for step in run["steps"] if step["ticker"] == "AAPL"] == [
        *("reports", "prices"),
    ]
    assert said(run, "AAPL", "prices") == ("done", "updated")
    with Session(world.engine) as session, session.begin():
        session.add(
            IdeaEnd(idea_id=idea, how="you_saw", day=START.date(), found_at=START, tests=[])
        )
        session.flush()
        kept = {"index_from": 1, "index_to": 1, "index_name": "S&P 500", "made_at": START}
        days = {"day": START.date(), "index_from_day": START.date(), "index_to_day": START.date()}
        session.add(IdeaResult(idea_id=idea, close=1, times=1, **kept, **days))
    world.wake(days=1)
    assert "AAPL" not in {step["ticker"] for step in page(client)["runs"][0]["steps"]}
