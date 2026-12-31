"""The record of ideas, with a real PostgreSQL. Ideas, prices and words are all invented."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from floor.agents.ideas.models import Idea, IdeaRun, IdeaSentence, IdeaTest
from floor.agents.models import CompanyFile, FileRun
from floor.app import create_app
from floor.companies import price_reading, reading
from floor.companies.models import Company
from floor.companies.store import take_in
from floor.core.database import get_session
from floor.core.settings import Settings, get_settings
from floor.prepare import migrate
from floor.record.look import Looks, look_at_all
from floor.record.routes import get_now
from floor.sources.company_reports import Figure
from floor.sources.prices import Currency
from tests.test_figures_database import Fake as Sec
from tests.test_figures_database import figure
from tests.test_figures_database import reading as read_of
from tests.test_prices_database import APPLE, BEZEQ, history

pytestmark = pytest.mark.database

LOGGED = date(2026, 6, 10)
MADE = datetime(2026, 6, 11, 9, tzinfo=UTC)
ENDS = date(2026, 9, 11)
SECRET = "Zebrafish: my neighbour works there"
SP, TA = "INDEX/SP500", "INDEX/TA125"


class World:
    def __init__(self, engine: Engine) -> None:
        self.engine, self.settings = engine, Settings()
        self.now = datetime(2026, 7, 1, 9, tzinfo=UTC)
        self.made = 0

    def prices(
        self, symbol: str, *closes: tuple[date, str], split: tuple[date, float] | None = None
    ) -> None:
        currency: Currency = "ILS" if symbol in ("BEZQ.TA", TA) else "USD"
        answer = history(*closes, currency=currency, split=split)
        with Session(self.engine) as session:
            read = lambda: answer  # noqa: E731
            assert price_reading.refresh(session, symbol, "Fake", read, self.settings) is None

    def log(self, ticker: str = "AAPL", **more: Any) -> int:
        """An idea as `agents/ideas` stores one."""
        self.made += 1
        name, outcome = f"run {self.made}", more.pop("outcome", "stands")
        made = more.pop("made", MADE)
        tests, watch = more.pop("tests", []), more.pop("watch", ["The supplier leaves."])
        with Session(self.engine) as session, session.begin():
            company = session.scalars(select(Company).where(Company.ticker == ticker)).one()
            common = {"company_id": company.id, "prompts": 1}
            run = {"state": "done", "steps_done": 0, "started_at": MADE, "ended_at": MADE}
            session.add(FileRun(id=name, text_ids="", **common, **run))
            session.add(IdeaRun(id=name, made_from="", **common, **run))
            session.flush()
            models = {"answered_by": "nobody", "reader": "r", "checker": "c"}
            counts = {"left_out": 0, "withheld": 0}
            file = CompanyFile(run_id=name, made_at=MADE, writer="w", **common, **models, **counts)
            session.add(file)
            session.flush()
            idea = Idea(
                **(common | models | counts),
                run_id=name,
                file_id=file.id,
                made_at=made,
                outcome=outcome,
                frame=None if outcome == "none" else "short",
                ends_on=None if outcome == "none" else more.pop("ends_on", ENDS),
                event_on=more.pop("event_on", None),
                revised=False,
                price=Decimal(more.pop("price", "100")),
                price_day=LOGGED,
                price_currency="ILS" if ticker == "BEZQ.TA" else "USD",
                price_source="Fake",
                published=[],
                unseen=[],
                analyst="a",
                challenger="b",
                sentences=[
                    IdeaSentence(
                        position=at,
                        part=part,
                        point=0,
                        kind="view",
                        text=words,
                        why="",
                        quotes=[],
                    )
                    for at, (part, words) in enumerate(
                        [("title", f"Idea {self.made}"), *(("watch", one) for one in watch)]
                    )
                ],
                tests=[IdeaTest(position=at, **one) for at, one in enumerate(tests)],
            )
            assert not more
            session.add(idea)
            session.flush()
            return idea.id

    def read(self, *figures: Figure) -> None:
        sec = Sec()
        sec.answer = read_of(*figures)
        with Session(self.engine) as session:
            company = session.scalars(select(Company).where(Company.ticker == "AAPL")).one()
            assert reading.refresh(session, company, sec) is None

    def look(self) -> Looks:
        return look_at_all(self.engine, self.settings, lambda: self.now)

    def rows(self, table: str) -> list[Any]:
        with self.engine.connect() as connection:
            return list(connection.execute(text(f"SELECT * FROM {table} ORDER BY 1")).mappings())


def below(value: str, by: date = date(2026, 8, 31)) -> dict[str, Any]:
    return {
        **{"measure": "closing_price", "span": "day", "way": "below", "currency": "USD"},
        **{"value": Decimal(value), "from_value": Decimal(100), "from_label": str(LOGGED)},
        "by": by,
    }


def sales_below(value: float, by: date = date(2026, 8, 31)) -> dict[str, Any]:
    return below(str(value), by) | {
        **{"measure": "sales", "span": "year", "from_label": "2025"},
        "from_value": Decimal(150),
    }


@pytest.fixture
def world(engine: Engine) -> World:
    migrate(engine)
    with Session(engine) as session, session.begin():
        take_in(session, [APPLE, BEZEQ])
    return World(engine)


@pytest.fixture
def client(world: World) -> Iterator[TestClient]:
    app = create_app()

    def one_session() -> Iterator[Session]:
        with Session(world.engine) as one:
            yield one

    app.dependency_overrides[get_session] = one_session
    app.dependency_overrides[get_settings] = lambda: world.settings
    app.dependency_overrides[get_now] = lambda: world.now
    with TestClient(app, base_url="http://localhost") as one:
        yield one


def ask(client: TestClient, path: str) -> Any:
    answer = client.get(path)
    assert answer.status_code == 200, answer.text
    return answer.json()


def tell(client: TestClient, idea: int, what: str, **said: Any) -> str | None:
    answer = client.post(f"/ideas/{idea}/{what}", json=said)
    assert answer.status_code == 200, answer.text
    why: str | None = answer.json()["why_not"]
    return why


def of(client: TestClient, idea: int) -> Any:
    return ask(client, f"/ideas/{idea}/record")


def june(day: int) -> date:
    return date(2026, 6, day)


# --- 1 and 2. Results, a split and a shekel share


def test_a_rise_beside_the_index_of_the_same_days(client: TestClient, world: World) -> None:
    idea = world.log()
    world.prices("AAPL", (june(9), "90"), (LOGGED, "100"), (june(30), "115"))
    # No index on the logged day: the one before it counts. The day after the share's does not.
    world.prices(SP, (june(9), "5000"), (june(30), "5250"), (date(2026, 7, 1), "9000"))
    assert of(client, idea)["row"]["result"] == {
        **{"why": None, "change": 0.15, "until": "2026-06-30", "old": False, "times": None},
        **{"index": "S&P 500", "index_change": 0.05, "final": False},
    }


def test_a_shekel_share_stands_beside_the_index_of_tel_aviv(
    client: TestClient, world: World
) -> None:
    idea = world.log("BEZQ.TA", price="8")
    world.prices("BEZQ.TA", (LOGGED, "8"), (june(30), "6"))
    world.prices(TA, (LOGGED, "4000"), (june(30), "3600"))
    world.prices(SP, (LOGGED, "5000"), (june(30), "5250"))
    result = of(client, idea)["row"]["result"]
    assert (result["change"], result["index"], result["index_change"]) == (-0.25, "TA-125", -0.1)


def test_a_split_changes_neither_the_logged_price_nor_the_result(
    client: TestClient, world: World
) -> None:
    idea = world.log(tests=[below("80")])
    world.prices("AAPL", (LOGGED, "100"), (june(15), "110"))
    world.prices(SP, (LOGGED, "5000"), (june(30), "5000"))
    world.prices("AAPL", (LOGGED, "10"), (june(15), "11"), (june(30), "12"), split=(june(20), 10))
    assert world.look() == Looks(ended=0, failed=0)  # 12 is not below 80
    found = of(client, idea)["row"]["result"]
    assert (found["change"], found["times"]) == (0.2, 10)
    assert ask(client, f"/ideas/{idea}")["price"]["value"] == "100"
    world.prices(
        *("AAPL", (LOGGED, "10"), (june(15), "11"), (june(30), "7.9")), split=(june(20), 10)
    )
    assert world.look().ended == 1
    [end] = world.rows("idea_ends")
    assert (end["how"], end["day"], end["value"]) == ("wrong_if", june(30), Decimal(79))
    assert of(client, idea)["row"]["end"]["decided"] == (
        "closing price USD 79.00 on 30 June 2026, Fake"
        " (counted in the shares of 10 June 2026: one of them became 10)"
    )


def test_a_price_shows_the_digits_that_decided(client: TestClient, world: World) -> None:
    idea = world.log("BEZQ.TA", price="5", tests=[below("4.48") | {"currency": "ILS"}])
    world.prices("BEZQ.TA", (LOGGED, "5"), (june(29), "4.48"), (june(30), "4.479"))
    world.look()
    assert of(client, idea)["row"]["end"]["decided"].startswith(
        "closing price ILS 4.479 on 30 June"
    )


# --- 3. The right day


def test_what_happened_while_the_computer_slept_keeps_its_day(
    client: TestClient, world: World
) -> None:
    idea = world.log(tests=[below("80"), below("90")])
    world.now = datetime(2026, 8, 20, 9, tzinfo=UTC)
    days = [(LOGGED, "100"), (june(18), "89"), (june(25), "79"), (date(2026, 8, 19), "120")]
    world.prices("AAPL", *days)
    world.prices(SP, (LOGGED, "5000"), (june(18), "4900"), (date(2026, 8, 19), "6000"))
    before = of(client, idea)["row"]["end"]
    assert (before["how"], before["day"], before["noted"]) == ("wrong_if", "2026-06-18", False)
    assert world.look() == Looks(ended=1)
    shown = of(client, idea)
    assert shown["row"]["end"] == before | {"noted": True}
    assert before["decided"] == "closing price USD 89.00 on 18 June 2026, Fake"
    assert shown["tests"] == [None, "met"]
    result = shown["row"]["result"]
    assert (result["change"], result["index_change"], result["final"]) == (-0.11, -0.02, True)
    # Later prices, and a later look, change nothing.
    world.prices("AAPL", *days, (date(2026, 8, 20), "300"))
    assert world.look() == Looks()
    assert of(client, idea)["row"] == shown["row"]


def test_a_report_ends_an_idea_on_the_day_it_was_filed(client: TestClient, world: World) -> None:
    idea = world.log(tests=[sales_below(120, by=date(2027, 3, 31))], ends_on=date(2027, 6, 11))
    world.prices("AAPL", (LOGGED, "100"), (date(2027, 2, 26), "95"))
    world.prices(SP, (LOGGED, "5000"), (date(2027, 2, 26), "5500"))
    world.now = datetime(2027, 2, 27, 9, tzinfo=UTC)
    sec = Sec()

    def read(*sales: int) -> None:
        sec.answer = read_of(*(figure(2025 + at, value) for at, value in enumerate(sales)))
        with Session(world.engine) as session:
            company = session.scalars(select(Company).where(Company.ticker == "AAPL")).one()
            assert reading.refresh(session, company, sec) is None

    read(110)  # the year that was known when it was logged never counts
    assert world.look() == Looks()
    assert of(client, idea)["tests"] == ["waiting"]
    read(110, 119)
    assert world.look() == Looks(ended=1)
    end = of(client, idea)["row"]["end"]
    assert (end["how"], end["day"]) == ("wrong_if", "2027-02-20")
    assert end["decided"] == "sales USD 119 in 2026, by its report on form 10-K"
    assert end["url"].startswith("https://www.sec.gov/")


def test_a_report_that_came_too_late_says_nothing(client: TestClient, world: World) -> None:
    idea = world.log(tests=[sales_below(120, by=date(2027, 2, 19))], ends_on=date(2027, 6, 11))
    world.prices("AAPL", (LOGGED, "100"), (date(2027, 2, 26), "95"))
    world.now = datetime(2027, 2, 27, 9, tzinfo=UTC)
    sec = Sec()
    sec.answer = read_of(figure(2025, 150), figure(2026, 119))
    with Session(world.engine) as session:
        company = session.scalars(select(Company).where(Company.ticker == "AAPL")).one()
        assert reading.refresh(session, company, sec) is None
    assert world.look() == Looks()
    assert of(client, idea)["tests"] == ["unknown"]


def later_reports(*more: Figure) -> list[Figure]:
    """2025 was known when the idea was logged. The report on 2026 came in February 2027."""
    return [figure(2025, 150), *more]


def restated(year: int, value: int, **more: Any) -> Figure:
    """What the report on the next year said about this one."""
    return figure(year, value, filed=year + 2, **more)


def replaced(year: int, value: int, **more: Any) -> Figure:
    return figure(year, value, current=False, stated_until=date(year + 1, 2, 20), **more)


FAR = date(2029, 6, 11)
AFTER = datetime(2028, 3, 1, 9, tzinfo=UTC)


def test_a_restated_year_counts_as_its_own_report_said(client: TestClient, world: World) -> None:
    """A part was sold, and the report on 2027 says less about 2026 than its own did."""
    fine = world.log(tests=[sales_below(120, by=FAR)], ends_on=FAR)
    world.prices("AAPL", (LOGGED, "100"), (date(2028, 2, 29), "95"))
    world.now = AFTER
    world.read(*later_reports(replaced(2026, 160), restated(2026, 110), figure(2027, 125)))
    assert world.look() == Looks()
    assert of(client, fine)["tests"] == ["waiting"]
    # The year after that is judged by its own report, too.
    low = world.log(tests=[sales_below(130, by=FAR)], ends_on=FAR)
    assert world.look() == Looks(ended=1)
    end = of(client, low)["row"]["end"]
    assert (end["day"], end["decided"][:17]) == ("2028-02-20", "sales USD 125 in ")


def test_a_year_that_was_too_low_stays_so_when_it_is_restated(
    client: TestClient, world: World
) -> None:
    idea = world.log(tests=[sales_below(120, by=FAR), below("50", by=FAR)], ends_on=FAR)
    world.prices("AAPL", (LOGGED, "100"), (date(2028, 2, 29), "95"))
    world.now = AFTER
    figures = later_reports(replaced(2026, 110), restated(2026, 160), figure(2027, 170))
    world.read(*figures)
    assert world.look() == Looks(ended=1)
    shown = of(client, idea)
    end = shown["row"]["end"]
    assert (end["day"], end["decided"]) == (
        "2027-02-20",
        "sales USD 110 in 2026, by its report on form 10-K",
    )
    # What stands beside its tests is kept with the end, whatever is read later.
    assert shown["tests"] == ["met", None]
    world.read(*later_reports(figure(2026, 999), figure(2027, 999)))
    assert of(client, idea)["tests"] == ["met", None]


@pytest.mark.parametrize("measure", ["sales_growth", "operating_margin"])
def test_growth_and_margin_take_both_figures_from_one_report(
    client: TestClient, world: World, measure: str
) -> None:
    """In the report on 2026: growth 165 against a restated 150, and a margin of 33 in 165, so 10%
    and 20%. The report on 2027 restates 2026 to 100 with 5, far below both tests."""
    value = Decimal("0.09" if measure == "sales_growth" else "0.19")
    test = sales_below(0, by=FAR) | {"measure": measure, "currency": None, "value": value}
    above, under = (
        world.log(tests=[test | {"value": value + more}], ends_on=FAR)
        for more in (Decimal(0), Decimal("0.02"))
    )
    world.prices("AAPL", (LOGGED, "100"), (date(2028, 2, 29), "95"))
    world.now = AFTER
    world.read(
        *(replaced(2025, 200), figure(2025, 150, filed=2027)),
        *(replaced(2026, 165), restated(2026, 100), figure(2027, 200)),
        replaced(2026, 33, measure="operating_profit"),
        restated(2026, 5, measure="operating_profit"),
        figure(2027, 60, measure="operating_profit"),
    )
    assert world.look() == Looks(ended=1)
    assert of(client, above)["row"]["end"] is None
    end = of(client, under)["row"]["end"]
    shown = "10.0% in 2026" if measure == "sales_growth" else "20.0% in 2026"
    assert end["day"] == "2027-02-20" and shown in end["decided"]


def test_a_year_that_only_a_later_report_gives_says_nothing(
    client: TestClient, world: World
) -> None:
    idea = world.log(tests=[sales_below(120, by=FAR)], ends_on=FAR)
    world.prices("AAPL", (LOGGED, "100"), (date(2028, 2, 29), "95"))
    world.now = AFTER
    world.read(*later_reports(restated(2026, 110)))
    assert world.look() == Looks()
    assert of(client, idea)["tests"] == ["waiting"]


# --- 4. Missing and old prices


def test_time_is_up_only_with_the_close_of_its_last_day(client: TestClient, world: World) -> None:
    idea = world.log(tests=[below("80", by=ENDS)])
    world.now = datetime(2026, 9, 20, 9, tzinfo=UTC)
    assert of(client, idea)["row"]["result"]["why"] == "no_prices"
    assert world.look() == Looks()
    world.prices("AAPL", (LOGGED, "100"), (date(2026, 9, 10), "120"))
    world.prices(SP, (LOGGED, "5000"), (date(2026, 9, 10), "5000"), (date(2026, 9, 14), "1"))
    assert world.look() == Looks()
    shown = of(client, idea)
    assert (shown["row"]["end"], shown["tests"]) == (None, ["unknown"])
    result = shown["row"]["result"]
    assert (result["change"], result["until"], result["old"]) == (0.2, "2026-09-10", True)
    # The 11th was a holiday, and the 14th proves it.
    world.prices("AAPL", (LOGGED, "100"), (date(2026, 9, 10), "120"), (date(2026, 9, 14), "70"))
    assert world.look() == Looks(ended=1)
    row = of(client, idea)["row"]
    assert (row["end"]["how"], row["end"]["day"]) == ("time_up", "2026-09-11")
    assert row["end"]["decided"] == "closing price USD 120.00 on 10 September 2026, Fake"
    assert (row["result"]["change"], row["result"]["final"]) == (0.2, True)


def test_prices_that_do_not_fit_the_logged_one_end_nothing(
    client: TestClient, world: World
) -> None:
    idea = world.log(tests=[below("80")])
    world.now = datetime(2026, 9, 20, 9, tzinfo=UTC)
    world.prices("AAPL", (LOGGED, "10"), (date(2026, 9, 18), "11"))
    assert world.look() == Looks()
    row = of(client, idea)["row"]
    assert (row["end"], row["result"]["why"]) == (None, "not_comparable")


def test_a_share_that_was_not_traded_for_weeks_still_ends(client: TestClient, world: World) -> None:
    idea = world.log()
    world.now = datetime(2026, 12, 1, 9, tzinfo=UTC)
    world.prices("AAPL", (LOGGED, "100"), (date(2026, 8, 20), "90"))
    assert world.look() == Looks() and of(client, idea)["row"]["waits"]
    world.prices("AAPL", (LOGGED, "100"), (date(2026, 8, 20), "90"), (date(2026, 10, 1), "50"))
    assert world.look() == Looks(ended=1)
    row = of(client, idea)["row"]
    assert (row["end"]["how"], row["result"]["change"], row["waits"]) == ("time_up", -0.1, False)


def test_a_close_from_before_the_idea_ends_it_on_its_own_day(
    client: TestClient, world: World
) -> None:
    idea = world.log(tests=[below("80")], made=datetime(2026, 6, 15, 9, tzinfo=UTC))
    world.prices("AAPL", (LOGGED, "100"), (june(12), "79"), (june(16), "85"))
    world.look()
    end = of(client, idea)["row"]["end"]
    assert end["day"] == "2026-06-15" and "79.00 on 12 June" in end["decided"]


def test_a_test_that_nothing_could_answer_says_so_after_the_end(
    client: TestClient, world: World
) -> None:
    idea = world.log(tests=[sales_below(120)])
    world.now = datetime(2026, 9, 20, 9, tzinfo=UTC)
    world.prices("AAPL", (LOGGED, "100"), (date(2026, 9, 18), "120"))
    sec = Sec()
    sec.answer = read_of(figure(2025, 150))
    with Session(world.engine) as session:
        company = session.scalars(select(Company).where(Company.ticker == "AAPL")).one()
        assert reading.refresh(session, company, sec) is None
    assert world.look() == Looks(ended=1)
    shown = of(client, idea)
    assert (shown["row"]["end"]["how"], shown["tests"]) == ("time_up", ["unknown"])


def test_time_is_not_up_while_its_reports_are_unread(client: TestClient, world: World) -> None:
    world.log(tests=[sales_below(120)])
    world.now = datetime(2026, 9, 20, 9, tzinfo=UTC)
    world.prices("AAPL", (LOGGED, "100"), (date(2026, 9, 18), "120"))
    assert world.look() == Looks()


def test_an_index_that_is_missing_is_waited_for(client: TestClient, world: World) -> None:
    idea = world.log(tests=[below("80")])
    world.prices("AAPL", (LOGGED, "100"), (june(25), "79"))
    world.prices(SP, (LOGGED, "5000"), (june(24), "5100"))
    assert world.look() == Looks(ended=1)
    result = of(client, idea)["row"]["result"]
    assert (result["change"], result["index_change"], result["final"]) == (-0.21, None, False)
    world.prices(SP, (LOGGED, "5000"), (june(24), "5100"), (june(25), "5200"))
    assert world.look() == Looks()
    result = of(client, idea)["row"]["result"]
    assert (result["index_change"], result["final"]) == (0.04, True)


def test_one_broken_idea_does_not_stop_the_others(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    from floor.record import look

    first, second = world.log(tests=[below("80")]), world.log(tests=[below("80")])
    world.prices("AAPL", (LOGGED, "100"), (june(25), "79"))
    real = look.end_of

    def end_of(stored: Any, idea: Idea, *more: Any) -> Any:
        if idea.id == first:
            raise ValueError("played")
        return real(stored, idea, *more)

    monkeypatch.setattr(look, "end_of", end_of)
    assert world.look() == Looks(ended=1, failed=1)
    assert [row["idea_id"] for row in world.rows("idea_ends")] == [second]


# --- 5. Rejected ideas, and the summary


def test_rejected_ideas_have_the_same_record_and_a_count_of_their_own(
    client: TestClient, world: World
) -> None:
    kept, rejected = world.log(tests=[below("80")]), world.log(outcome="rejected")
    none, waits = world.log(outcome="none"), world.log(outcome="doubts")
    world.now = datetime(2026, 9, 20, 9, tzinfo=UTC)
    last = date(2026, 9, 11)
    world.prices("AAPL", (LOGGED, "100"), (june(25), "79"), (last, "130"))
    world.prices(SP, (LOGGED, "5000"), (june(25), "5000"), (last, "5500"))
    world.settings = Settings(record_least_ended=2)
    assert world.look() == Looks(ended=3)
    shown = ask(client, "/record")
    assert [one["idea"]["id"] for one in shown["rows"]] == [waits, rejected, kept]
    assert [one["id"] for one in shown["none"]] == [none]
    assert shown["summary"]["kept"] == {
        **{"logged": 2, "open": 0, "ended": 2, "how": {"wrong_if": 1, "time_up": 1}},
        **{"with_result": 2, "above_index": 1, "too_early": False},
    }
    assert shown["summary"]["rejected"]["too_early"]
    assert shown["summary"]["rejected"]["how"] == {"time_up": 1}
    assert client.get(f"/ideas/{none}/record").status_code == 404


# --- What the owner does


def test_the_owner_ends_an_idea_with_a_reason(client: TestClient, world: World) -> None:
    idea = world.log()
    world.prices("AAPL", (LOGGED, "100"), (june(30), "110"))
    world.prices(SP, (LOGGED, "5000"), (june(30), "5000"))
    assert tell(client, idea, "end", reason=" \n ") is not None
    assert tell(client, idea, "end", reason="x" * 1001) == (
        "That is too long. It can have 1000 characters."
    )
    assert world.rows("idea_ends") == []
    assert tell(client, idea, "end", reason=SECRET) is None
    row = of(client, idea)["row"]
    assert (row["end"]["how"], row["end"]["day"], row["end"]["reason"]) == (
        *("you", "2026-07-01", SECRET),
    )
    # The close of that day is not known yet.
    assert (row["result"]["why"], row["result"]["final"]) == ("no_close_yet", False)
    assert "ended before" in str(tell(client, idea, "end", reason="Again."))
    world.prices("AAPL", (LOGGED, "100"), (june(30), "110"), (date(2026, 7, 1), "120"))
    world.prices(SP, (LOGGED, "5000"), (date(2026, 7, 1), "5000"))
    world.look()
    result = of(client, idea)["row"]["result"]
    assert (result["change"], result["final"]) == (0.2, True)


def test_an_idea_that_had_ended_by_itself_keeps_that_end(client: TestClient, world: World) -> None:
    idea = world.log(tests=[below("80")])
    world.prices("AAPL", (LOGGED, "100"), (june(25), "79"))
    assert "ended before" in str(tell(client, idea, "end", reason="Enough."))
    assert [(row["how"], row["day"]) for row in world.rows("idea_ends")] == [("wrong_if", june(25))]


def test_an_idea_ended_at_once_never_gets_a_number(client: TestClient, world: World) -> None:
    idea = world.log()
    world.now = MADE
    assert tell(client, idea, "end", reason="Enough.") is None
    world.prices("AAPL", (LOGGED, "100"), (june(15), "110"))
    assert of(client, idea)["row"]["result"]["why"] == "ended_at_once"


def test_the_owner_is_reminded_of_what_only_they_can_check(
    client: TestClient, world: World
) -> None:
    idea = world.log(event_on=date(2026, 7, 10))
    alone = world.log(event_on=date(2026, 7, 10), watch=[])

    def reminded(day: date, number: int = idea) -> bool:
        world.now = datetime(day.year, day.month, day.day, 9, tzinfo=UTC)
        asked: bool = of(client, number)["row"]["you_check"]
        return asked

    assert not reminded(date(2026, 7, 9))
    assert reminded(date(2026, 7, 10)) and not reminded(date(2026, 7, 10), alone)
    assert tell(client, idea, "check", happened=False) is None
    assert not reminded(date(2026, 7, 10)) and not reminded(ENDS - timedelta(days=15))
    assert reminded(ENDS - timedelta(days=14))
    # Its time is up before the owner looked. The answer still counts.
    world.prices("AAPL", (LOGGED, "100"), (date(2026, 9, 11), "120"))
    world.look()
    assert reminded(date(2026, 9, 20))
    assert tell(client, idea, "check", happened=True) is None
    shown = of(client, idea)
    assert (shown["row"]["end"]["how"], shown["happened"]) == ("you_saw", True)
    assert [row["how"] for row in world.rows("idea_ends")] == ["time_up"] * 2
    assert not reminded(date(2026, 9, 21))


def test_what_the_owner_saw_ends_an_open_idea(client: TestClient, world: World) -> None:
    idea = world.log()
    assert tell(client, idea, "check", happened=True) is None
    end = of(client, idea)["row"]["end"]
    assert (end["how"], end["day"], end["decided"]) == ("you_saw", "2026-07-01", "")


# --- 6 and 7. Feedback


def test_a_changed_mind_adds_a_row_and_the_newest_counts(client: TestClient, world: World) -> None:
    idea, other = world.log(), world.log(outcome="rejected")
    assert tell(client, idea, "feedback", opinion="useful", reason="both_sides", note="A") is None
    for _ in range(2):  # pressed twice
        assert tell(client, idea, "feedback", opinion="not_useful", reason="too_risky") is None
    assert tell(client, other, "feedback", opinion="knew_it") is None
    said = of(client, idea)["feedback"]
    assert [(one["opinion"], one["reason"], one["note"]) for one in said] == [
        *(("not_useful", "too_risky", ""), ("useful", "both_sides", "A")),
    ]
    summary = ask(client, "/record")["summary"]
    assert summary["opinions"] == {"not_useful": 1, "knew_it": 1}
    assert summary["reasons"] == {"too_risky": 1}
    assert client.post(f"/ideas/{idea}/feedback", json={"opinion": "great"}).status_code == 422


def test_no_log_holds_the_owners_words(
    client: TestClient, world: World, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    idea = world.log()
    assert tell(client, idea, "feedback", opinion="useful", note=SECRET) is None
    assert SECRET not in str(ask(client, "/record"))  # nor the list
    refused = client.post(f"/ideas/{idea}/feedback", json={"opinion": SECRET, "note": SECRET})
    assert refused.status_code == 422 and "Zebrafish" not in refused.text
    # The database refuses the row, and its own words about that would hold the note.
    with world.engine.begin() as connection:
        connection.execute(
            text("ALTER TABLE idea_feedback ADD CHECK (note NOT LIKE '%Zebra%') NOT VALID")
        )
    broken = client.post(
        f"/ideas/{idea}/feedback", json={"opinion": "knew_it", "note": f"{SECRET}!"}
    )
    assert broken.status_code == 500 and "Zebrafish" not in broken.text
    assert "not stored" in caplog.text and "Zebrafish" not in caplog.text


@pytest.mark.parametrize("table", ["idea_ends", "idea_results", "idea_checks", "idea_feedback"])
def test_the_record_never_changes(client: TestClient, world: World, table: str) -> None:
    idea = world.log(tests=[below("80")])
    world.prices("AAPL", (LOGGED, "100"), (june(25), "79"))
    world.prices(SP, (LOGGED, "5000"), (june(25), "5000"))
    tell(client, idea, "feedback", opinion="useful")
    tell(client, idea, "check", happened=False)
    world.look()
    assert len(world.rows(table)) == 1
    for change in (f"UPDATE {table} SET idea_id = idea_id", f"DELETE FROM {table}"):
        with pytest.raises(DBAPIError, match="never changes"), world.engine.begin() as one:
            one.execute(text(change))
