"""Storing prices, and what the screens get of them. All prices are invented."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from floor.app import create_app
from floor.companies.list_file import ListedCompany
from floor.companies.price_reading import current, series_of, splits_of
from floor.companies.routes import get_prices, get_today
from floor.companies.store import take_in
from floor.core.database import get_session
from floor.prepare import migrate
from floor.refresh import refresh_all
from floor.sources.prices import Close, Currency, History, Index, PriceError, Split

pytestmark = pytest.mark.database

TODAY = date(2026, 12, 30)  # a Wednesday
APPLE = ListedCompany(name="Apple", ticker="AAPL", market="US", sec_id=320193, reports="domestic")
BEZEQ = ListedCompany(name="Bezeq", ticker="BEZQ.TA", market="IL", reports="none")


class Fake:
    source = "Fake"

    def __init__(self) -> None:
        self.shares: dict[str, History | PriceError] = {}
        self.rate: History | PriceError = PriceError("unreachable", "nothing set")
        self.indexes: dict[str, History | PriceError] = {
            "S&P 500": daily("7000", 5),
            "TA-125": daily("4000", 5, currency="ILS"),
        }

    def share(self, ticker: str) -> History:
        return self.give(self.shares.get(ticker, PriceError("unknown_ticker", ticker)))

    def dollar(self) -> History:
        return self.give(self.rate)

    def index(self, name: Index) -> History:
        return self.give(self.indexes[name])

    def give(self, answer: History | PriceError) -> History:
        if isinstance(answer, PriceError):
            raise answer
        return answer


def history(
    *closes: tuple[date, str],
    currency: Currency = "USD",
    cut: bool = False,
    split: tuple[date, float] | None = None,
) -> History:
    found = tuple(Close(day, Decimal(value)) for day, value in closes)
    splits = (Split(split[0], Decimal(str(split[1])), Decimal(1)),) if split else ()
    return History("Example Inc.", currency, found, splits, cut)


def daily(value: str, days: int, last: date = date(2026, 12, 29), **more: Any) -> History:
    return history(*((last - timedelta(days=n), value) for n in range(days - 1, -1, -1)), **more)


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
    app.dependency_overrides[get_prices] = lambda: fake
    app.dependency_overrides[get_today] = lambda: TODAY
    with TestClient(app, base_url="http://localhost") as one:
        yield one


def refresh(client: TestClient, path: str = "/companies/AAPL/prices") -> Any:
    answer = client.post(f"{path}/refresh")
    assert answer.status_code == 200, answer.text
    return answer.json()["problem"]


def page(client: TestClient, ticker: str = "AAPL", **choice: str) -> Any:
    answer = client.get(f"/companies/{ticker}/prices", params=choice)
    assert answer.status_code == 200, answer.text
    return answer.json()


def row(client: TestClient, place: int = 0) -> Any:
    return client.get("/companies").json()[place]["price"]


def stored(engine: Engine) -> list[Any]:
    with engine.connect() as connection:
        return list(connection.execute(text("SELECT * FROM prices ORDER BY series_id, day")))


YEAR = history(
    (date(2025, 12, 26), "80"),  # a Friday; nothing on the 29th of December 2025
    (date(2026, 11, 27), "125"),
    (date(2026, 12, 24), "110"),
    (date(2026, 12, 29), "100"),
)


def test_changes_use_the_nearest_earlier_real_price(client: TestClient, fake: Fake) -> None:
    assert page(client)["reading"] is None
    assert row(client) is None
    fake.shares["AAPL"] = YEAR
    assert refresh(client) is None
    last = page(client)["last"]
    assert (last["value"], last["day"], last["old"], last["rate"]) == (
        "100",
        "2026-12-29",
        False,
        None,
    )
    assert last["day_change"] == {"value": pytest.approx(-10 / 110), "since": "2026-12-24"}
    assert last["month_change"] == {"value": pytest.approx(-0.2), "since": "2026-11-27"}
    assert last["year_change"] == {"value": pytest.approx(0.25), "since": "2025-12-26"}
    listed = row(client)
    assert (listed["value"], listed["currency"], listed["old"]) == ("100", "USD", False)
    assert listed["day_change"] == last["day_change"]


def test_the_chart_starts_where_the_change_does(client: TestClient, fake: Fake) -> None:
    fake.shares["AAPL"] = YEAR
    refresh(client)
    days = {
        span: [[point["day"][2:] for point in line] for line in page(client, span=span)["lines"]]
        for span in ("month", "year", "five_years")
    }
    assert days["month"] == [["26-11-27"], ["26-12-24", "26-12-29"]]  # 27 days without a price
    assert days["year"] == [["25-12-26"], *days["month"]]
    assert days["five_years"] == days["year"]


def test_less_than_a_year_of_history_gives_no_number(client: TestClient, fake: Fake) -> None:
    fake.shares["AAPL"] = daily("10", 100)
    refresh(client)
    last = page(client)["last"]
    assert last["month_change"]["value"] == 0
    assert last["year_change"] == {"value": None, "since": None}
    fake.shares["AAPL"] = daily("10", 1)
    fake.shares["BEZQ.TA"] = daily("10", 1)
    refresh(client, "/companies/BEZQ.TA/prices")
    assert row(client, 1)["day_change"]["value"] is None


@pytest.mark.parametrize(("day", "old"), [(25, False), (24, True)])
def test_old_is_before_the_last_three_weekdays(
    client: TestClient, fake: Fake, day: int, old: bool
) -> None:
    fake.shares["AAPL"] = daily("10", 9, last=date(2026, 12, day))
    refresh(client)
    assert (page(client)["last"]["old"], row(client)["old"]) == (old, old)


def test_each_day_in_the_other_currency(client: TestClient, fake: Fake) -> None:
    fake.shares["BEZQ.TA"] = history(
        (date(2026, 12, 28), "8"), (date(2026, 12, 29), "9"), currency="ILS"
    )
    refresh(client, "/companies/BEZQ.TA/prices")
    shown = page(client, "BEZQ.TA", currency="USD")
    assert (shown["currency"], shown["own_currency"], shown["last"]) == ("USD", "ILS", None)
    fake.rate = history((date(2026, 12, 24), "4"), (date(2026, 12, 29), "3"), currency="ILS")
    assert refresh(client, "/dollar") is None
    last = page(client, "BEZQ.TA", currency="USD")["last"]
    assert Decimal(last["value"]) == 3
    assert last["rate"] == {"value": "3", "day": "2026-12-29"}
    assert last["day_change"]["value"] == pytest.approx(0.5)  # from 8 / 4 to 9 / 3
    own = page(client, "BEZQ.TA", currency="ILS")["last"]
    assert (own["value"], own["rate"]) == ("9", None)


def test_a_rate_that_stopped_long_ago_converts_nothing_new(client: TestClient, fake: Fake) -> None:
    fake.shares["AAPL"] = daily("10", 60)
    fake.rate = daily("4", 5, last=date(2026, 12, 10), currency="ILS")
    refresh(client)
    refresh(client, "/dollar")
    shown = page(client, currency="ILS")
    assert (shown["last"], shown["lines"]) == (None, [])


@pytest.mark.parametrize("problem", ["unreachable", "refused", "unknown_ticker", "odd"])
def test_after_a_failure_the_last_prices_stay(client: TestClient, fake: Fake, problem: Any) -> None:
    fake.shares["AAPL"] = YEAR
    refresh(client)
    before = page(client)
    fake.shares["AAPL"] = PriceError(problem, "no")
    assert refresh(client) == problem
    after = page(client)
    assert (after["last"], after["lines"]) == (before["last"], before["lines"])
    assert after["reading"]["read_at"] == before["reading"]["read_at"]
    assert after["reading"]["tried_at"] > before["reading"]["tried_at"]
    assert (after["reading"]["problem"], row(client)["problem"]) == (problem, problem)
    fake.shares["AAPL"] = YEAR
    assert refresh(client) is None
    assert page(client)["reading"]["problem"] is None


def test_refreshing_twice_adds_no_copies(client: TestClient, fake: Fake, engine: Engine) -> None:
    fake.shares["AAPL"] = YEAR
    refresh(client)
    before = [one[:3] for one in stored(engine)]
    refresh(client)
    assert [one[:3] for one in stored(engine)] == before


def test_after_a_split_no_older_price_is_left_in_the_chart(
    client: TestClient, fake: Fake, engine: Engine
) -> None:
    fake.shares["AAPL"] = daily("100", 40, last=date(2026, 12, 28))
    refresh(client)
    # The source no longer has the oldest day, and gives the others divided by ten.
    fake.shares["AAPL"] = daily("10", 40, split=(date(2026, 12, 29), 10))
    assert refresh(client) is None
    shown = page(client, span="five_years")
    assert {point["value"] for line in shown["lines"] for point in line} == {10}
    assert shown["last"]["day_change"]["value"] == 0
    assert len(stored(engine)) == 41  # nothing was deleted


@pytest.mark.parametrize(
    "broken",
    [
        daily("10", 1),  # a share taken off the market answers with one day
        daily("10", 400, last=date(2026, 12, 28)),
        daily("10", 60),
        daily("1000", 400),
        daily("1000", 400, last=date(2026, 12, 30), split=(date(2026, 12, 30), 1.1)),
        daily("10", 400, currency="ILS"),
    ],
    ids=["one day", "newest gone", "older gone", "unit", "unit beside a split", "currency"],
)
def test_a_step_back_is_not_believed(
    client: TestClient, fake: Fake, engine: Engine, broken: History
) -> None:
    fake.shares["AAPL"] = daily("10", 400)
    refresh(client)
    before = stored(engine)
    fake.shares["AAPL"] = broken
    assert refresh(client) == "odd"
    assert stored(engine) == before
    # The source stays with it for a week: then what we have was the wrong one.
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE price_series SET doubted_since = now() - interval '6 days'")
        )
    assert refresh(client) == "odd"
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE price_series SET doubted_since = now() - interval '7 days'")
        )
    assert refresh(client) == ("odd" if len(broken.closes) == 1 else None)
    assert page(client)["last"]["value"] == str(
        10 if len(broken.closes) == 1 else broken.closes[-1].value
    )


def test_another_odd_answer_starts_the_week_again(
    client: TestClient, fake: Fake, engine: Engine
) -> None:
    def week_ago() -> None:
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE price_series SET doubted_since = now() - interval '8 days'")
            )

    fake.shares["AAPL"] = daily("10", 400)
    refresh(client)
    fake.shares["AAPL"] = daily("1000", 400)
    refresh(client)
    for other in (daily("9000", 400), daily("9000", 400, currency="ILS")):
        week_ago()
        fake.shares["AAPL"] = other
        assert refresh(client) == "odd"
    week_ago()
    fake.shares["AAPL"] = daily("9100", 401, last=date(2026, 12, 30), currency="ILS")
    assert refresh(client) is None  # the same as before, with a day more


def test_a_thin_share_may_lose_its_oldest_days(client: TestClient, fake: Fake) -> None:
    """Five years move on, and the next price after the oldest is a month later."""
    late = [(date(2026, 12, 29) - timedelta(days=n), "10") for n in range(20, -1, -1)]
    fake.shares["AAPL"] = history((date(2021, 12, 29), "9"), (date(2022, 2, 20), "9"), *late)
    refresh(client)
    fake.shares["AAPL"] = history((date(2022, 2, 20), "9"), *late, (date(2026, 12, 30), "10"))
    assert refresh(client) is None


def test_a_refresh_in_the_middle_of_a_page_never_shows_its_leftovers(
    client: TestClient, fake: Fake, engine: Engine
) -> None:
    fake.shares["AAPL"] = daily("10", 40, last=date(2026, 12, 28))
    refresh(client)
    with Session(engine) as session:
        series_of(session, "AAPL")  # a page has begun
        fake.shares["AAPL"] = daily("10", 40)  # without the oldest day, which stays stored
        refresh(client)
        assert current(session, "AAPL")[-1].day == date(2026, 12, 29)


def test_what_the_database_refuses_is_an_odd_answer(client: TestClient, fake: Fake) -> None:
    fake.shares["AAPL"] = history((date(2026, 12, 29), "-1"))
    assert refresh(client) == "odd"
    assert page(client)["last"] is None


def test_unknown_choices_and_companies(client: TestClient) -> None:
    assert client.get("/companies/NONE/prices").status_code == 404
    assert client.get("/companies/AAPL/prices?span=decade").status_code == 422
    assert client.get("/companies/AAPL/prices?currency=EUR").status_code == 422


def test_the_whole_list(client: TestClient, fake: Fake, capsys: pytest.CaptureFixture[str]) -> None:
    def ask(method: str, path: str) -> Any:
        if path == "/companies/AAPL/refresh":
            return {"problem": "no_contact"}
        if path.endswith("/news/refresh"):
            return {"problem": "unreachable" if "AAPL" in path else None}
        return client.request(method, path).raise_for_status().json()

    news = "AAPL news: Yahoo did not answer in time; the last ones stay\n"
    news += "BEZQ.TA news: updated\n"
    fake.rate = daily("4", 5, currency="ILS")
    fake.shares["BEZQ.TA"] = daily("8", 5, currency="ILS")
    assert not refresh_all(ask)
    said = capsys.readouterr().out
    assert "SEC_CONTACT=" in said
    assert "Dollar in shekels: updated\n" in said
    assert "AAPL prices: Yahoo has no prices under this ticker" in said
    # A problem with one source stops no other.
    assert said.endswith("BEZQ.TA prices: updated\n" + news)
    assert "S&P 500 and TA-125: updated\n" in said
    fake.rate = PriceError("refused", "")
    assert not refresh_all(ask)
    said = capsys.readouterr().out
    assert "Dollar in shekels: Yahoo refused; the last ones stay\n" in said
    assert said.endswith("BEZQ.TA prices: updated\n" + news)


def test_each_index_is_kept_also_when_the_other_one_fails(
    client: TestClient, fake: Fake, engine: Engine
) -> None:
    fake.indexes["S&P 500"] = PriceError("refused", "")
    assert refresh(client, "/indexes") == "refused"
    with Session(engine) as session:
        assert current(session, "INDEX/SP500") == []
        assert current(session, "INDEX/TA125")[-1].value == 4000
    fake.indexes["S&P 500"] = daily("7000", 5)
    assert refresh(client, "/indexes") is None
    with Session(engine) as session:
        assert current(session, "INDEX/SP500")[-1].value == 7000
    assert [one["ticker"] for one in client.get("/companies").json()] == ["AAPL", "BEZQ.TA"]


def test_only_the_splits_of_the_last_good_reading_count(
    client: TestClient, fake: Fake, engine: Engine
) -> None:
    def kept() -> list[Split] | None:
        with Session(engine) as session:
            return splits_of(session, "AAPL")

    assert kept() is None
    fake.shares["AAPL"] = daily("10", 30, split=(date(2026, 12, 15), 4))
    refresh(client)
    assert kept() == [Split(date(2026, 12, 15), Decimal(4), Decimal(1))]
    fake.shares["AAPL"] = PriceError("unreachable", "")
    refresh(client)
    assert kept() == [Split(date(2026, 12, 15), Decimal(4), Decimal(1))]
    fake.shares["AAPL"] = daily("10", 30)  # the source took it back
    refresh(client)
    assert kept() == []
    with engine.begin() as connection:  # as after an update of the app
        connection.execute(text("UPDATE price_series SET splits_read_at = NULL"))
    assert kept() is None
