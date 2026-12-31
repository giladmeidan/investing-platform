"""Storing announcements, and what the pages get of them."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from floor.app import create_app
from floor.companies import announcement_reading as reading
from floor.companies import store
from floor.companies.list_file import ListedCompany
from floor.companies.routes import get_announcements, get_company_reports, get_today
from floor.core.database import get_session
from floor.core.settings import Settings
from floor.prepare import migrate
from floor.refresh import refresh_announcements
from floor.sources.announcements import Document, Filing
from floor.sources.company_reports import Passage, Problem, SourceError
from tests.test_report_text_database import APPLE, BEZEQ
from tests.test_report_text_database import Fake as Reports

pytestmark = pytest.mark.database

NOW = datetime(2025, 6, 1, 9, tzinfo=UTC)


def filing(day: date, *items: str, form: str = "8-K") -> Filing:
    number = f"0000000001-{day:%y}-{day:%m%d}77"
    return Filing(number, form, day, items, f"https://www.sec.gov/{number}.htm")


def page(kind: str, first: int, *texts: str, title: str = "") -> Document:
    return Document(
        *(kind, "", f"https://www.sec.gov/{kind}.htm", None, title, 0),
        passages=tuple(Passage(at, "text", one, "a") for at, one in enumerate(texts, first)),
    )


MAIN = page("8-K", 1, "The cover - of it")
NEWS = page("EX-99.1", 2, "Good news", "More of it", title="Good news about a factory")
PDF = Document("EX-99.2", "Slides", "https://www.sec.gov/slides.pdf", "format")

NEW = filing(date(2025, 5, 20), "2.02", "9.01")
SAME_DAY = filing(date(2025, 5, 1), "5.02")  # the day of the quarterly report
EARLY = filing(date(2025, 3, 1), form="6-K")


class Wire:
    source = "SEC"

    def __init__(self) -> None:
        self.filings: tuple[Filing, ...] = (NEW, SAME_DAY, EARLY)
        self.pages: dict[str, tuple[Document, ...] | Problem] = {}
        self.problem: Problem | None = None  # of the list
        self.since: list[date] = []
        self.asked: list[str] = []

    def listed(self, sec_id: int, since: date) -> tuple[Filing, ...]:
        self.since.append(since)
        if self.problem:
            raise SourceError(self.problem, "set by the test")
        return tuple(one for one in self.filings if one.filed_on >= since)

    def text(self, sec_id: int, filing: Filing) -> tuple[Document, ...]:
        self.asked.append(filing.number)
        found = self.pages.get(filing.number, (MAIN, NEWS))
        if isinstance(found, str):
            raise SourceError(found, "set by the test")
        return found


@pytest.fixture
def wire() -> Wire:
    return Wire()


@pytest.fixture
def client(engine: Engine, wire: Wire) -> Iterator[TestClient]:
    migrate(engine)
    with Session(engine) as session, session.begin():
        store.take_in(session, [APPLE, BEZEQ])
    app = create_app()

    def one_session() -> Iterator[Session]:
        with Session(engine) as one:
            yield one

    app.dependency_overrides[get_session] = one_session
    app.dependency_overrides[get_company_reports] = lambda: Reports()
    app.dependency_overrides[get_announcements] = lambda: wire
    app.dependency_overrides[get_today] = lambda: NOW.date()
    with TestClient(app, base_url="http://localhost") as one:
        yield one


def ask(client: TestClient, method: str, path: str) -> Any:
    answer = client.request(method, path)
    assert answer.status_code == 200, answer.text
    return answer.json()


def refresh(
    engine: Engine, wire: Wire, days: int = 0, seconds: float = 45, ticks: float = 0
) -> reading.Outcome:
    """`ticks`: so many seconds pass between two looks at the clock."""
    passed = [0.0]

    def clock() -> float:
        passed[0] += ticks
        return passed[0]

    with Session(engine) as session:
        company = store.shown_one(session, "AAPL")
        assert company is not None
        return reading.refresh(
            *(session, company, wire, Settings(announcement_seconds=seconds)),
            now=lambda: NOW + timedelta(days=days),
            clock=clock,
        )


def shown(client: TestClient) -> Any:
    return ask(client, "GET", "/companies/AAPL/announcements")


def states(client: TestClient) -> dict[str, str]:
    page = shown(client)
    return {one["number"]: one["state"] for one in [*page["since_report"], *page["earlier"]]}


def stored(engine: Engine) -> list[Any]:
    tables = ("announcements", "announcement_documents", "announcement_passages")
    with engine.connect() as connection:
        return [
            [tuple(row) for row in connection.execute(text(f"SELECT * FROM {one} ORDER BY 1, 2"))]
            for one in tables
        ]


def test_the_list_since_the_last_report_and_before_it(
    client: TestClient, engine: Engine, wire: Wire
) -> None:
    assert shown(client)["reading"] is None
    assert refresh(engine, wire) == reading.Outcome(None, 3, 0)
    assert wire.since == [date(2024, 6, 1)]  # 12 months
    page = shown(client)
    assert page["last_report"] is None and len(page["since_report"]) == 3  # no report is known
    ask(client, "POST", "/companies/AAPL/refresh")
    page = shown(client)
    assert page["last_report"]["filed_on"] == "2025-05-01"
    assert [one["number"] for one in page["since_report"]] == [NEW.number, SAME_DAY.number]
    assert [one["number"] for one in page["earlier"]] == [EARLY.number]
    first = page["since_report"][0]
    assert (first["items"], first["title"], first["url"], first["state"]) == (
        ["2.02", "9.01"],
        "Good news about a factory",
        NEW.url,
        "read",
    )


def test_a_second_reading_stores_nothing_twice_and_asks_for_no_text_again(
    client: TestClient, engine: Engine, wire: Wire
) -> None:
    refresh(engine, wire)
    before = stored(engine)
    assert refresh(engine, wire) == reading.Outcome(None, 0, 0)
    assert len(wire.asked) == 3
    assert stored(engine) == before


def test_later_only_new_ones_are_read_and_a_long_pause_leaves_no_gap(
    client: TestClient, engine: Engine, wire: Wire
) -> None:
    refresh(engine, wire)
    later = filing(date(2025, 8, 1))
    wire.filings = (later, *wire.filings)
    assert refresh(engine, wire, days=100).read == 1
    assert wire.asked[3:] == [later.number]
    assert wire.since == [date(2024, 6, 1)] * 2


def test_a_text_that_was_stored_never_changes(
    client: TestClient, engine: Engine, wire: Wire
) -> None:
    refresh(engine, wire)
    before = stored(engine)
    wire.filings = tuple(
        filing(one.filed_on, "8.01", form=one.form) for one in (NEW, SAME_DAY, EARLY)
    )
    wire.pages = {NEW.number: (page("8-K", 1, "changed"),)}
    refresh(engine, wire, days=1)
    assert stored(engine) == before


def test_what_the_page_of_one_shows(client: TestClient, engine: Engine, wire: Wire) -> None:
    wire.pages[NEW.number] = (MAIN, NEWS, PDF)
    refresh(engine, wire)
    path = f"/companies/AAPL/announcements/{NEW.number}"
    page = ask(client, "GET", path)
    assert page["announcement"]["state"] == "partly"
    assert [(one["kind"], one["why_not"], one["passages"]) for one in page["documents"]] == [
        ("8-K", None, 1),
        ("EX-99.1", None, 2),
        ("EX-99.2", "format", 0),
    ]
    assert page["document"] == 2  # the press release first
    assert [(one["number"], one["text"]) for one in page["passages"]] == [
        (2, "Good news"),
        (3, "More of it"),
    ]
    cover = ask(client, "GET", f"{path}?document=1")["passages"][0]
    assert cover["url"] == "https://www.sec.gov/8-K.htm#a:~:text=The%20cover%20%2D%20of%20it"
    assert ask(client, "GET", f"{path}?document=3")["passages"] == []
    assert ask(client, "GET", f"{path}?document=9")["document"] == 2
    assert client.get("/companies/AAPL/announcements/none").status_code == 404


def test_slides_in_pictures_are_partly_read(client: TestClient, engine: Engine, wire: Wire) -> None:
    wire.pages[NEW.number] = (replace(MAIN, pictures=9, in_pictures=True),)
    refresh(engine, wire)
    assert states(client)[NEW.number] == "partly"
    page = ask(client, "GET", f"/companies/AAPL/announcements/{NEW.number}")
    assert page["documents"][0]["in_pictures"] is True


def test_one_without_any_text_is_listed(client: TestClient, engine: Engine, wire: Wire) -> None:
    wire.pages[NEW.number] = (PDF,)
    assert refresh(engine, wire).read == 3
    assert states(client)[NEW.number] == "unreadable"
    assert ask(client, "GET", f"/companies/AAPL/announcements/{NEW.number}")["passages"] == []


@pytest.mark.parametrize("problem", ["unreachable", "refused", "no_contact", "odd"])
def test_after_a_problem_with_the_list_the_old_ones_stay(
    client: TestClient, engine: Engine, wire: Wire, problem: Problem
) -> None:
    refresh(engine, wire)
    before = stored(engine)
    wire.problem = problem
    assert refresh(engine, wire, days=2) == reading.Outcome(problem, 0, 0, of_list=True)
    assert stored(engine) == before
    assert shown(client)["reading"] == {
        "read_at": "2025-06-01T09:00:00Z",
        "tried_at": "2025-06-03T09:00:00Z",
        "problem": problem,
    }


@pytest.mark.parametrize("problem", ["unreachable", "refused"])
def test_a_source_that_is_away_ends_the_reading_and_the_next_goes_on(
    client: TestClient, engine: Engine, wire: Wire, problem: Problem
) -> None:
    wire.pages[SAME_DAY.number] = problem
    assert refresh(engine, wire) == reading.Outcome(problem, 1, 2)
    assert wire.asked == [NEW.number, SAME_DAY.number]
    assert states(client)[SAME_DAY.number] == "waiting"
    assert shown(client)["reading"]["problem"] == problem
    # The one that went wrong comes last, so it never holds up the others.
    assert refresh(engine, wire) == reading.Outcome(problem, 1, 1)
    assert wire.asked[2:] == [EARLY.number, SAME_DAY.number]
    del wire.pages[SAME_DAY.number]
    for _ in range(5):
        refresh(engine, wire)
    assert states(client)[SAME_DAY.number] == "read"
    assert shown(client)["reading"]["problem"] is None


def test_one_odd_announcement_stops_no_other_and_is_given_up_after_three_days(
    client: TestClient, engine: Engine, wire: Wire
) -> None:
    wire.pages[NEW.number] = "odd"
    assert refresh(engine, wire) == reading.Outcome("odd", 2, 1)
    refresh(engine, wire)  # the same day counts once
    assert refresh(engine, wire, days=1).left == 1
    assert states(client)[NEW.number] == "waiting"
    assert refresh(engine, wire, days=2).left == 0
    assert states(client)[NEW.number] == "failed"
    asked = len(wire.asked)
    assert refresh(engine, wire, days=3) == reading.Outcome(None, 0, 0)
    assert len(wire.asked) == asked


@pytest.mark.parametrize("problem", ["unreachable", "refused"])
def test_pages_that_never_come_hold_up_nothing_and_are_asked_for_ever_less(
    client: TestClient, engine: Engine, wire: Wire, problem: Problem
) -> None:
    wire.pages = {NEW.number: problem, SAME_DAY.number: problem}
    refresh(engine, wire)
    refresh(engine, wire)  # NEW and SAME_DAY went wrong once; EARLY is read
    refresh(engine, wire)
    del wire.pages[SAME_DAY.number]
    refresh(engine, wire, days=1)
    refresh(engine, wire, days=1)
    assert states(client)[SAME_DAY.number] == "read"
    for day in range(2, 6):
        refresh(engine, wire, days=day)
    assert states(client)[NEW.number] == "failed"
    asked = len(wire.asked)
    assert refresh(engine, wire, days=6) == reading.Outcome(None, 0, 0)
    assert len(wire.asked) == asked
    # The source may have been away for days. So it is asked once more, a week later.
    del wire.pages[NEW.number]
    assert refresh(engine, wire, days=20).read == 1


def test_a_reading_ends_after_a_while_and_says_what_is_left(
    client: TestClient, engine: Engine, wire: Wire
) -> None:
    assert refresh(engine, wire, seconds=0, ticks=1) == reading.Outcome(None, 1, 2)
    assert refresh(engine, wire, seconds=0, ticks=1) == reading.Outcome(None, 1, 1)
    assert refresh(engine, wire, seconds=0, ticks=1) == reading.Outcome(None, 1, 0)


def test_a_text_that_the_database_refuses_leaves_nothing(
    client: TestClient, engine: Engine, wire: Wire
) -> None:
    wire.pages[NEW.number] = (MAIN, MAIN)  # the same number twice
    assert refresh(engine, wire) == reading.Outcome("odd", 2, 1)
    assert states(client)[NEW.number] == "waiting"
    assert len(stored(engine)[1]) == 4


def test_two_readings_at_once_store_one_text(engine: Engine, client: TestClient) -> None:
    wire = Wire()
    wire.pages = dict.fromkeys((NEW.number, SAME_DAY.number, EARLY.number), "unreachable")
    refresh(engine, wire)
    with engine.connect() as connection:
        number = connection.scalar(text("SELECT min(id) FROM announcements"))
    assert isinstance(number, int)
    read: list[int] = []

    def second() -> None:
        with Session(engine) as session, session.begin():
            read.append(reading.save_text(session, number, (MAIN,), NOW))

    with Session(engine) as session, session.begin():
        assert reading.save_text(session, number, (MAIN,), NOW) == 1
        other = threading.Thread(target=second)
        other.start()
        other.join(0.5)
        assert other.is_alive()  # it waits for the first one
    other.join()
    assert read == [0]


def test_another_number_on_the_list_begins_anew(
    client: TestClient, engine: Engine, wire: Wire
) -> None:
    refresh(engine, wire)
    other = ListedCompany(name="Apple", ticker="AAPL", market="US", sec_id=7, reports="domestic")
    with Session(engine) as session, session.begin():
        store.take_in(session, [other, BEZEQ])
    page = shown(client)
    assert (page["reading"], page["since_report"], page["earlier"]) == (None, [], [])
    wire.problem = "unreachable"
    refresh(engine, wire)
    assert shown(client)["reading"]["read_at"] is None


def test_a_limited_company_has_none(client: TestClient) -> None:
    assert client.post("/companies/BEZQ.TA/announcements/refresh").status_code == 409
    assert ask(client, "GET", "/companies/BEZQ.TA/announcements")["since_report"] == []


def test_make_refresh_goes_on_until_all_are_read(capsys: pytest.CaptureFixture[str]) -> None:
    answers = [
        {"problem": None, "read": 30, "left": 25},
        {"problem": None, "read": 24, "left": 1},
        {"problem": "odd", "read": 0, "left": 1},
    ]
    assert refresh_announcements(lambda method, path: answers.pop(0), "AAPL") == "odd"
    assert capsys.readouterr().out == (
        "AAPL announcements: the SEC's answer could not be used, 54 new, 1 still without "
        "their text; what was read before stays\n"
    )
