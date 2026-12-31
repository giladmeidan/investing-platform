"""Storing the text of reports, and what the reading page gets of it."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from floor.app import create_app
from floor.companies import text_reading
from floor.companies.list_file import ListedCompany
from floor.companies.routes import get_announcements, get_company_reports
from floor.companies.store import take_in
from floor.core.database import get_session
from floor.prepare import migrate
from floor.refresh import refresh_reports
from floor.sources.company_reports import (
    Cover,
    Part,
    Passage,
    Problem,
    Reading,
    Report,
    ReportText,
    Security,
    SourceError,
)
from floor.sources.report_parts import RULES
from tests.no_announcements import NoAnnouncements

pytestmark = pytest.mark.database

APPLE = ListedCompany(name="Apple", ticker="AAPL", market="US", sec_id=320193, reports="domestic")
BEZEQ = ListedCompany(name="Bezeq", ticker="BEZQ.TA", market="IL", reports="none")


def report(form: str, filed_on: date) -> Report:
    number = f"0000000001-{filed_on:%y}-{filed_on:%m%d}01"
    return Report(number, form, filed_on, None, f"https://www.sec.gov/{number}.htm")


OLD = report("10-K", date(2024, 2, 1))
YEAR = report("10-K", date(2025, 2, 1))
QUARTER = report("10-Q", date(2025, 5, 1))


COVER = Cover((Security("AAPL", "Common Stock"), Security("AAPL30", "Notes")), Decimal(1000))


def made(word: str, rules: int = RULES) -> ReportText:
    """Business is there, the risks are elsewhere, and management's view is not found."""
    return ReportText(
        rules,
        1000,
        (
            Part(
                *("business", "found", "Item 1. Business", "b1"),
                (Passage(1, "heading", "Shops", "b1"), Passage(2, "text", f"{word} - one", "b2")),
            ),
            Part("risks", "elsewhere", "Item 1A", "", (Passage(3, "table", "See | page 9", ""),)),
            Part("management", "not_found", "", "", ()),
        ),
        COVER,
    )


class Fake:
    source = "SEC"

    def __init__(self) -> None:
        self.reports: tuple[Report, ...] = (YEAR, QUARTER, OLD)
        self.texts: dict[str, ReportText | Problem] = {
            OLD.url: made("old"),
            YEAR.url: made("year"),
            QUARTER.url: made("quarter"),
        }
        self.asked: list[str] = []

    def read(self, sec_id: int) -> Reading:
        return Reading("Apple Inc.", "none", self.reports, ())

    def text(self, form: str, url: str) -> ReportText:
        self.asked.append(url)
        found = self.texts[url]
        if isinstance(found, str):
            raise SourceError(found, "set by the test")
        return found


@pytest.fixture
def fake() -> Fake:
    return Fake()


@pytest.fixture
def client(engine: Engine, fake: Fake) -> Iterator[TestClient]:
    migrate(engine)
    with Session(engine) as session, session.begin():
        take_in(session, [APPLE, BEZEQ])
    app = create_app()

    def one_session() -> Iterator[Session]:
        with Session(engine) as one:
            yield one

    app.dependency_overrides[get_session] = one_session
    app.dependency_overrides[get_company_reports] = lambda: fake
    app.dependency_overrides[get_announcements] = NoAnnouncements
    with TestClient(app, base_url="http://localhost") as one:
        yield one


def ask(client: TestClient, method: str, path: str) -> Any:
    answer = client.request(method, path)
    assert answer.status_code == 200, answer.text
    return answer.json()


def refresh(client: TestClient) -> Any:
    ask(client, "POST", "/companies/AAPL/refresh")
    return ask(client, "POST", "/companies/AAPL/texts/refresh")["problem"]


def page(client: TestClient, which: str = "annual", part: str = "") -> Any:
    return ask(client, "GET", f"/companies/AAPL/texts/{which}{f'?part={part}' if part else ''}")


def stored(engine: Engine) -> list[Any]:
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT text_id, number, text FROM report_passages ORDER BY text_id, number")
        )
        return [tuple(row) for row in rows]


def test_before_any_reading_there_is_nothing(client: TestClient) -> None:
    assert ask(client, "GET", "/companies/AAPL/texts") == []
    assert page(client)["text"] is None
    assert ask(client, "POST", "/companies/AAPL/texts/refresh") == {"problem": None}


def test_the_newest_annual_and_the_later_quarterly_report_are_read(
    client: TestClient, fake: Fake
) -> None:
    assert refresh(client) is None
    assert fake.asked == [YEAR.url, QUARTER.url]
    states = ask(client, "GET", "/companies/AAPL/texts")
    assert [(one["which"], one["shown"]["url"]) for one in states] == [
        ("annual", YEAR.url),
        ("quarterly", QUARTER.url),
    ]


def test_a_quarterly_report_from_before_the_annual_one_is_not_read(
    client: TestClient, fake: Fake
) -> None:
    fake.reports = (report("10-Q", date(2024, 11, 1)), YEAR)
    refresh(client)
    assert fake.asked == [YEAR.url]
    assert page(client, "quarterly")["text"] is None


def test_a_correction_is_not_taken_for_the_whole_report(client: TestClient, fake: Fake) -> None:
    fake.reports = (report("10-K/A", date(2025, 4, 1)), YEAR)
    refresh(client)
    assert fake.asked == [YEAR.url]


def test_a_form_without_rules_is_said_and_not_asked_for(client: TestClient, fake: Fake) -> None:
    fake.reports = (report("40-F", date(2025, 4, 1)),)
    assert refresh(client) is None
    (state,) = ask(client, "GET", "/companies/AAPL/texts")
    assert (state["readable"], state["shown"], fake.asked) == (False, None, [])


def test_what_the_page_shows(client: TestClient) -> None:
    refresh(client)
    shown = page(client)
    assert [(one["name"], one["state"], one["passages"]) for one in shown["parts"]] == [
        ("business", "found", 2),
        ("risks", "elsewhere", 1),
        ("management", "not_found", 0),
    ]
    assert shown["part"] == "business"
    assert shown["passages"] == [
        {
            "number": 1,
            "kind": "heading",
            "text": "Shops",
            "url": f"{YEAR.url}#b1:~:text=Shops",
        },
        {
            "number": 2,
            "kind": "text",
            "text": "year - one",
            "url": f"{YEAR.url}#b2:~:text=year%20%2D%20one",
        },
    ]
    assert page(client, part="risks")["passages"][0]["url"] == YEAR.url
    assert page(client, part="management")["passages"] == []


def test_reading_again_asks_for_nothing_and_changes_nothing(
    client: TestClient, engine: Engine, fake: Fake
) -> None:
    refresh(client)
    before = stored(engine)
    fake.texts[YEAR.url] = made("changed")
    assert refresh(client) is None
    assert len(fake.asked) == 2
    assert stored(engine) == before


def test_new_rules_make_a_new_edition_and_the_old_passages_stay(
    client: TestClient, engine: Engine, fake: Fake, monkeypatch: pytest.MonkeyPatch
) -> None:
    refresh(client)
    before = stored(engine)
    monkeypatch.setattr(text_reading, "RULES", RULES + 1)
    cover = Cover((Security("AAPL", "Common Stock"),), None, True)
    fake.texts[YEAR.url] = replace(made("better", RULES + 1), cover=cover)
    fake.texts[QUARTER.url] = "unreachable"
    assert refresh(client) == "unreachable"
    assert stored(engine)[: len(before)] == before
    assert page(client)["passages"][1]["text"] == "better - one"
    # What the first page says is replaced: only the newest reading of it counts.
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT title, shares, depositary, report_covers.rules FROM report_covers"
                " JOIN report_securities USING (report_id) ORDER BY rules, position"
            )
        )
        assert [tuple(row) for row in rows] == [
            ("Common Stock", 1000, False, RULES),
            ("Notes", 1000, False, RULES),
            ("Common Stock", None, True, RULES + 1),
        ]
    assert page(client, "quarterly", "risks")["passages"][0]["text"] == "See | page 9"


@pytest.mark.parametrize("problem", ["unreachable", "refused", "odd", "no_contact"])
def test_after_a_problem_the_last_text_stays(
    client: TestClient, fake: Fake, problem: Problem
) -> None:
    fake.reports = (OLD,)
    refresh(client)
    fake.reports = (OLD, YEAR)
    fake.texts[YEAR.url] = problem
    assert refresh(client) == problem
    shown = page(client)
    assert shown["text"]["newest"]["url"] == YEAR.url
    assert shown["text"]["shown"]["url"] == OLD.url
    assert shown["text"]["last_try"]["problem"] == problem
    assert shown["passages"][1]["text"] == "old - one"

    fake.texts[YEAR.url] = made("year")
    assert refresh(client) is None
    assert page(client)["text"]["last_try"]["problem"] is None
    assert page(client)["passages"][1]["text"] == "year - one"


def test_one_bad_report_does_not_stop_the_other_but_a_refusal_does(
    client: TestClient, fake: Fake
) -> None:
    fake.texts[YEAR.url] = "odd"
    assert refresh(client) == "odd"
    assert page(client, "quarterly", "risks")["passages"]
    fake.asked, fake.texts[YEAR.url] = [], "refused"
    fake.reports = (YEAR, report("10-Q", date(2025, 8, 1)))
    assert refresh(client) == "refused"
    assert fake.asked == [YEAR.url]


def test_a_text_that_the_database_refuses_leaves_nothing(
    client: TestClient, engine: Engine, fake: Fake
) -> None:
    broken = made("year")
    fake.texts[YEAR.url] = ReportText(RULES, 1, (*broken.parts[:2], broken.parts[0]))
    assert refresh(client) == "odd"
    assert page(client)["text"]["shown"] is None
    assert len(stored(engine)) == 3  # the quarterly one


def test_two_readings_at_once_store_one_text(client: TestClient, engine: Engine) -> None:
    ask(client, "POST", "/companies/AAPL/refresh")
    with engine.connect() as connection:
        report_id = connection.scalar(text("SELECT min(id) FROM reports"))
    assert isinstance(report_id, int)
    failed: list[Exception] = []

    def second() -> None:
        try:
            with Session(engine) as session, session.begin():
                text_reading.save(session, report_id, made("year"))
        except Exception as error:
            failed.append(error)

    with Session(engine) as session, session.begin():
        text_reading.save(session, report_id, made("year"))
        other = threading.Thread(target=second)
        other.start()
        other.join(0.5)
        assert other.is_alive()  # it waits for the first one
    other.join()
    assert failed == []
    assert len(stored(engine)) == 3


def test_a_company_without_reports(client: TestClient) -> None:
    assert client.post("/companies/BEZQ.TA/texts/refresh").status_code == 409
    assert ask(client, "GET", "/companies/BEZQ.TA/texts") == []


def test_make_refresh_reads_the_text_too(
    client: TestClient, fake: Fake, capsys: pytest.CaptureFixture[str]
) -> None:
    fake.texts[QUARTER.url] = "unreachable"
    companies = ask(client, "GET", "/companies")
    assert not refresh_reports(lambda method, path: ask(client, method, path), companies)
    assert capsys.readouterr().out.splitlines() == [
        "AAPL: updated",
        "AAPL report text: the SEC did not answer in time; the last text stays",
        "AAPL announcements: updated, 0 new",
        "BEZQ.TA: limited, it files no reports with the SEC",
    ]


def test_a_report_read_before_its_first_page_was_kept_is_read_once_more(
    client: TestClient, fake: Fake, engine: Engine
) -> None:
    def covers() -> list[Any]:
        with engine.connect() as connection:
            rows = connection.execute(
                text(
                    "SELECT symbol, title, shares FROM report_covers"
                    " JOIN report_securities USING (report_id) ORDER BY report_id, position"
                )
            )
            return [tuple(row) for row in rows]

    refresh(client)
    both = [("AAPL", "Common Stock", 1000), ("AAPL30", "Notes", 1000)] * 2
    assert covers() == both
    before = stored(engine)
    with engine.begin() as connection:  # as an update of the app finds it
        connection.execute(text("DELETE FROM report_securities"))
        connection.execute(text("DELETE FROM report_covers"))
    fake.asked.clear()
    assert refresh(client) is None
    assert sorted(fake.asked) == sorted([YEAR.url, QUARTER.url])
    assert (covers(), stored(engine)) == (both, before)  # no passage twice
    fake.asked.clear()
    refresh(client)
    assert fake.asked == []
