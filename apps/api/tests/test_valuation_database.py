"""The price against the profit, from what is stored. All of it is invented and worked out by
hand. The reports come out each 20 February, for calendar years."""

from __future__ import annotations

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
from floor.companies.list_file import ListedCompany
from floor.companies.routes import get_company_reports, get_prices, get_today
from floor.companies.store import take_in
from floor.core.database import get_session
from floor.prepare import migrate
from floor.sources.company_reports import (
    Cover,
    Figure,
    Measure,
    Reading,
    Report,
    ReportText,
    Security,
)
from floor.sources.prices import Split
from floor.sources.report_parts import RULES
from tests.test_prices_database import Fake as FakePrices
from tests.test_prices_database import history

pytestmark = pytest.mark.database

APPLE = ListedCompany(name="Apple", ticker="AAPL", market="US", sec_id=320193, reports="domestic")
IN_TEL_AVIV = ListedCompany(
    name="Tower", ticker="TSEM.TA", market="IL", sec_id=928876, reports="foreign"
)
COMMON = Cover((Security("AAPL", "Common Stock"),))


def report(filed: int) -> Report:
    number = f"0000000001-{filed - 2000}-000001"
    url = f"https://www.sec.gov/{number}.htm"
    return Report(number, "10-K", date(filed, 2, 20), date(filed - 1, 12, 31), url)


def figure(
    year: int,
    value: str,
    filed: int | None = None,
    until: int | None = None,
    current: bool = True,
    measure: Measure = "profit_per_share",
    currency: str = "USD",
) -> Figure:
    first = filed or year + 1
    return Figure(
        *(measure, "year", str(year), date(year, 1, 1), date(year, 12, 31), Decimal(value)),
        *(currency, report(first), current, date(until or first, 2, 20)),
    )


class FakeReports:
    source = "SEC"

    def __init__(self) -> None:
        self.figures: tuple[Figure, ...] = ()
        self.cover = COMMON
        self.coverage: Any = "figures"

    def read(self, sec_id: int) -> Reading:
        reports = {one.report.number: one.report for one in self.figures}
        newest_first = tuple(sorted(reports.values(), key=lambda one: one.filed_on, reverse=True))
        return Reading("Example", self.coverage, newest_first, self.figures)

    def text(self, form: str, url: str) -> ReportText:
        return ReportText(RULES, 1, (), self.cover)


class World:
    def __init__(self) -> None:
        self.reports, self.prices = FakeReports(), FakePrices()
        self.client: TestClient

    def page(self, ticker: str = "AAPL") -> Any:
        for path in ("refresh", "texts/refresh", "prices/refresh"):
            answer = self.client.post(f"/companies/{ticker}/{path}")
            assert answer.json()["problem"] is None, path
        return self.look(ticker)

    def look(self, ticker: str = "AAPL") -> Any:
        answer = self.client.get(f"/companies/{ticker}/valuation")
        assert answer.status_code == 200, answer.text
        return answer.json()


@pytest.fixture
def world(engine: Engine) -> Iterator[World]:
    migrate(engine)
    with Session(engine) as session, session.begin():
        take_in(session, [APPLE, IN_TEL_AVIV])
    app, made = create_app(), World()

    def one_session() -> Iterator[Session]:
        with Session(engine) as one:
            yield one

    app.dependency_overrides[get_session] = one_session
    app.dependency_overrides[get_company_reports] = lambda: made.reports
    app.dependency_overrides[get_prices] = lambda: made.prices
    app.dependency_overrides[get_today] = lambda: date(2026, 12, 30)
    with TestClient(app, base_url="http://localhost") as client:
        made.client = client
        yield made


def ends(**prices: str) -> list[tuple[date, str]]:
    """y2025="80": the price at the end of 2025. The last one is that of 29 December 2026."""
    closes = [
        (date(int(name[1:]), 12, 30), value) for name, value in prices.items() if name != "now"
    ]
    return [*closes, (date(2026, 12, 29), prices["now"])]


def numbers(page: Any) -> dict[str, Any]:
    return {one["label"]: one["years"] or one["why"] for one in page["past"]}


def test_a_company_without_splits(world: World) -> None:
    world.reports.figures = tuple(
        figure(year, value, until=min(year + 3, 2026))
        for year, value in ((2021, "2"), (2022, "4"), (2023, "5"), (2024, "4"), (2025, "8"))
    )
    world.prices.shares["AAPL"] = history(
        *ends(y2021="50", y2022="60", y2023="100", y2024="120", y2025="160", now="200")
    )
    page = world.page()
    assert page["why"] is None
    assert numbers(page) == {"2025": 20, "2024": 30, "2023": 20, "2022": 15, "2021": 25}
    assert (page["lowest"], page["highest"], page["unsure"]) == (15, 30, [])
    # Everything that the number is made of stands beside it.
    today = page["today"]
    assert (today["label"], today["years"], today["year_end"]) == ("2025", 25, "2025-12-31")
    assert (today["price"]["value"], today["price"]["day"]) == ("200", "2026-12-29")
    assert (today["profit"]["value"], today["profit"]["today"]) == ("8", "8")
    assert today["profit"]["report"]["url"] == report(2026).url
    assert (today["profit"]["corrected"], today["profit"]["splits"]) == (False, [])
    assert page["past"][0]["price"]["day"] == "2025-12-30"


SPLIT = (
    figure(2022, "20", until=2024),  # stated in the old shares only
    figure(2023, "30", until=2024, current=False),
    figure(2023, "3", filed=2025, until=2026),
    figure(2024, "4", until=2026),
    figure(2025, "5"),
)
AROUND_IT = ends(y2022="40", y2023="60", y2024="100", y2025="100", now="110")
TEN_FOR_ONE = (date(2024, 6, 10), 10)


def test_a_split_between_two_of_the_years(world: World) -> None:
    """The prices have it worked in. Without that, 2022 would be 2 years of profit, not 20."""
    world.reports.figures = SPLIT
    world.prices.shares["AAPL"] = history(*AROUND_IT, split=TEN_FOR_ONE)
    page = world.page()
    assert numbers(page) == {"2025": 20, "2024": 25, "2023": 20, "2022": 20}
    assert page["unsure"] == []
    oldest, moved = page["past"][3]["profit"], page["past"][2]["profit"]
    assert (oldest["value"], oldest["today"]) == ("20", "2")
    assert oldest["splits"] == [{"day": "2024-06-10", "new": "10", "old": "1"}]
    # The later report has it in its own figure, and that is no correction.
    assert (moved["value"], moved["today"], moved["splits"]) == ("3", "3", [])
    assert moved["corrected"] is False


def test_what_cannot_be_placed_leaves_out_the_years_before_it(world: World) -> None:
    """A spin-off looks like a split in the source. No figure moved by it."""
    world.reports.figures = SPLIT
    odd = Split(date(2025, 3, 3), Decimal(1281), Decimal(1000))
    held = history(*AROUND_IT, split=TEN_FOR_ONE)
    world.prices.shares["AAPL"] = replace(held, splits=(*held.splits, odd))
    page = world.page()
    assert numbers(page) == {"2025": 20, "2024": "split", "2023": "split", "2022": "split"}
    assert (page["today"]["years"], page["unsure"]) == (22, ["2025-03-03"])
    assert page["past"][1]["profit"]["today"] == "4"  # as the report has it
    assert (page["lowest"], page["highest"]) == (None, None)  # one year is no range


def test_a_split_that_the_prices_do_not_show_yet_stops_everything(world: World) -> None:
    world.reports.figures = SPLIT
    tomorrow = Split(date(2026, 12, 30), Decimal(4), Decimal(1))
    held = history(*AROUND_IT, split=TEN_FOR_ONE)
    world.prices.shares["AAPL"] = replace(held, splits=(*held.splits, tomorrow))
    page = world.page()
    assert set(numbers(page).values()) == {page["today"]["why"]} == {"split"}


def test_no_number_where_it_would_mean_nothing(world: World) -> None:
    world.reports.figures = (
        figure(2021, "-2"),
        figure(2022, "0.01"),
        figure(2024, "0.10"),  # and nothing for 2023
        figure(2025, "3"),
    )
    world.prices.shares["AAPL"] = history(
        *ends(y2021="50", y2022="50", y2023="50", y2024="50", now="60")
    )
    page = world.page()
    assert numbers(page) == {
        **{"2025": "no_price", "2024": "too_many", "2023": "no_profit"},
        **{"2022": "near_zero", "2021": "loss"},
    }
    assert page["today"]["years"] == 20


def test_an_old_profit_says_nothing_about_today(world: World) -> None:
    world.reports.figures = (figure(2023, "4", until=2025), figure(2024, "5"))
    world.prices.shares["AAPL"] = history(*ends(y2023="40", y2024="50", now="60"))
    page = world.page()
    assert numbers(page) == {"2024": 10, "2023": 10}
    assert (page["today"]["years"], page["today"]["why"]) == (None, "old_profit")


def test_a_last_price_from_before_the_year_ended_is_not_todays(world: World) -> None:
    world.reports.figures = (figure(2024, "5"), figure(2025, "8"))
    world.prices.shares["AAPL"] = history((date(2024, 12, 30), "50"), (date(2025, 6, 2), "60"))
    today = world.page()["today"]
    assert (today["years"], today["why"]) == (None, "no_price")


@pytest.mark.parametrize(
    ("currency", "profit", "now", "last"),
    [("USD", "2", 25, 20), ("ILS", "8", 25, 15)],
)
def test_a_dollar_profit_against_a_price_in_shekels(
    world: World, currency: str, profit: str, now: int, last: int
) -> None:
    """Each price at the rate of its own day: 200 shekels at 4, and 120 shekels at 3."""
    world.reports.cover = Cover((Security("TSEM", "Ordinary Shares"),))
    world.reports.figures = (figure(2025, profit, currency=currency),)
    world.prices.shares["TSEM.TA"] = history(*ends(y2025="120", now="200"), currency="ILS")
    page = world.page("TSEM.TA")
    if currency == "USD":
        assert (page["today"]["why"], page["today"]["price"]["rate"]) == ("no_rate", None)
        world.prices.rate = history(*ends(y2025="3", now="4"), currency="ILS")
        assert world.client.post("/dollar/refresh").json()["problem"] is None
        page = world.look("TSEM.TA")
        assert page["today"]["price"]["rate"] == {"value": "4", "day": "2026-12-29"}
    assert (page["today"]["years"], page["past"][0]["years"]) == (now, last)


def test_a_profit_in_shekels_against_a_price_in_dollars(world: World) -> None:
    world.reports.figures = (figure(2025, "8", currency="ILS"),)
    world.prices.shares["AAPL"] = history(*ends(y2025="20", now="50"))
    world.prices.rate = history(*ends(y2025="3", now="4"), currency="ILS")
    world.client.post("/dollar/refresh")
    page = world.page()
    assert (page["today"]["years"], page["past"][0]["years"]) == (25, 7.5)


FIVE = "American Depositary Shares, each representing five common shares"
CLASSES = (Security("AAPL", "Class A Common Stock"), Security("AAPB", "Class B Common Stock"))


@pytest.mark.parametrize(
    ("cover", "why"),
    [
        (Cover((Security("AAPL", FIVE),)), "several"),
        (Cover((Security("AAPL", FIVE.replace("five common shares", "one share")),)), None),
        (Cover(), "unknown_share"),
        (Cover((Security("OTHER", "Common Stock"),)), "unknown_share"),
        # A net profit of 800 at 8 a share is 100 shares.
        (Cover(CLASSES, Decimal(104)), None),
        (Cover(CLASSES, Decimal(150)), "two_kinds"),
        (Cover(CLASSES), "two_kinds"),
    ],
)
def test_only_the_share_that_the_profit_is_for(world: World, cover: Cover, why: str | None) -> None:
    world.reports.cover = cover
    world.reports.figures = (figure(2025, "8"), figure(2025, "800", measure="net_profit"))
    world.prices.shares["AAPL"] = history(*ends(y2025="80", now="80"))
    page = world.page()
    assert page["why"] == why
    assert (page["today"] is None) == (why is not None)


def test_what_is_still_missing_is_named(world: World, engine: Engine) -> None:
    def why() -> Any:
        return world.look()["why"]

    assert why() == "no_figures"
    world.reports.figures = (figure(2025, "8"),)
    world.client.post("/companies/AAPL/refresh")
    assert why() == "no_prices"
    world.prices.shares["AAPL"] = history(*ends(y2025="80", now="80"))
    world.client.post("/companies/AAPL/prices/refresh")
    assert why() == "no_cover"
    world.client.post("/companies/AAPL/texts/refresh")
    assert why() is None
    with engine.begin() as connection:  # as an update of the app finds it
        connection.execute(text("UPDATE price_series SET splits_read_at = NULL"))
    assert why() == "read_again"
    world.reports.figures = (figure(2025, "8", currency="EUR"),)
    world.page()
    assert why() == "currency"
    world.reports.coverage, world.reports.figures = "unsupported", ()
    world.client.post("/companies/AAPL/refresh")
    assert why() == "unsupported"
    assert world.client.get("/companies/NONE/valuation").status_code == 404


def test_a_correction_is_said(world: World) -> None:
    world.reports.figures = (
        figure(2024, "4", current=False),
        figure(2024, "5", filed=2026),
        figure(2025, "8"),
    )
    world.prices.shares["AAPL"] = history(*ends(y2024="50", y2025="80", now="80"))
    page = world.page()
    assert [one["profit"]["corrected"] for one in page["past"]] == [False, True]
    assert numbers(page) == {"2025": 10, "2024": 10}
