"""Storing what was read, and the page made of it."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from floor.app import create_app
from floor.companies.list_file import ListedCompany
from floor.companies.routes import get_announcements, get_company_reports
from floor.companies.store import take_in
from floor.core.database import get_session
from floor.core.settings import Settings
from floor.prepare import migrate
from floor.refresh import refresh_reports
from floor.sources.company_reports import (
    Figure,
    Measure,
    Reading,
    Report,
    ReportText,
    SourceError,
)
from floor.sources.sec import SampleReports
from tests.no_announcements import NoAnnouncements

pytestmark = pytest.mark.database

SAMPLES = SampleReports(Path(__file__).parent / "samples", Settings())
APPLE = ListedCompany(name="Apple", ticker="AAPL", market="US", sec_id=320193, reports="domestic")
BEZEQ = ListedCompany(name="Bezeq", ticker="BEZQ.TA", market="IL", reports="none")


class Fake:
    source = "SEC"

    def __init__(self) -> None:
        self.answer: Reading | SourceError = SourceError("unreachable", "nothing set")

    def read(self, sec_id: int) -> Reading:
        if isinstance(self.answer, SourceError):
            raise self.answer
        return self.answer

    def text(self, form: str, url: str) -> ReportText:
        return SAMPLES.text(form, url)


def report(filed: int) -> Report:
    number = f"0000000001-{filed - 2000}-000001"
    url = f"https://www.sec.gov/{number}"
    return Report(number, "10-K", date(filed, 2, 20), date(filed - 1, 12, 31), url)


def figure(year: int, value: int, measure: Measure = "sales", **more: Any) -> Figure:
    filed = more.pop("filed", year + 1)
    whole = Figure(
        *(measure, "year", str(year), date(year, 1, 1), date(year, 12, 31)),
        *(Decimal(value), "USD", report(filed), True, date(filed + 2, 2, 20)),
    )
    return replace(whole, **more)


def reading(*figures: Figure) -> Reading:
    reports = {one.report.number: one.report for one in figures}
    return Reading("Example Inc.", "figures", tuple(reports.values()), figures)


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


def refresh(client: TestClient, ticker: str = "AAPL") -> Any:
    answer = client.post(f"/companies/{ticker}/refresh")
    assert answer.status_code == 200, answer.text
    return answer.json()["problem"]


def page(client: TestClient, ticker: str = "AAPL") -> Any:
    answer = client.get(f"/companies/{ticker}")
    assert answer.status_code == 200, answer.text
    return answer.json()


def table(engine: Engine, name: str) -> list[Any]:
    with engine.connect() as connection:
        return list(connection.execute(text(f"SELECT * FROM {name} ORDER BY 1")))


def test_real_answers_reach_the_page(client: TestClient, fake: Fake) -> None:
    assert page(client)["reading"] is None
    fake.answer = SAMPLES.read(320193)
    assert refresh(client) is None
    shown = page(client)
    assert shown["reading"]["company_name"] == "Apple Inc."
    assert [year["label"] for year in shown["years"]] == ["2026", "2025", "2024", "2023", "2022"]
    assert len(shown["quarters"]) == 8
    year = shown["years"][1]
    assert year["sales"]["value"] == "416161000000"
    assert year["sales"]["report"]["url"].endswith("/000032019325000079/aapl-20250927.htm")
    # 416161 / 391035 - 1, and 133050 / 416161, by hand
    assert year["sales_growth"]["value"] == pytest.approx(0.064255, abs=1e-6)
    assert year["operating_margin"]["value"] == pytest.approx(0.319708, abs=1e-6)
    # The oldest year shown has a growth too: 394328 / 365817 - 1
    assert shown["years"][4]["sales_growth"]["value"] == pytest.approx(0.077938, abs=1e-6)
    # Q3 2026 against Q3 2025: 109417 / 94036 - 1
    assert shown["quarters"][0]["label"] == "Q3 2026"
    assert shown["quarters"][0]["sales_growth"]["value"] == pytest.approx(0.163565, abs=1e-6)
    # Nine months to 27 June 2026 without the six to 28 March: 116996 - 82627, by hand
    cash = shown["quarters"][0]["operating_cash_flow"]
    assert cash["value"] == "34369000000"
    assert [(one["value"], one["end"]) for one in cash["calculated_from"]] == [
        ("116996000000", "2026-06-27"),
        ("82627000000", "2026-03-28"),
    ]
    assert cash["report"]["filed_on"] == "2026-07-31"
    assert len(cash["ids"]) == 2
    assert all(quarter["operating_cash_flow"] for quarter in shown["quarters"])
    assert shown["quarters"][2]["label"] == "Q1 2026"
    assert shown["quarters"][2]["operating_cash_flow"]["calculated_from"] == []


def test_refreshing_twice_adds_no_copies(client: TestClient, fake: Fake, engine: Engine) -> None:
    def everything() -> tuple[list[Any], list[Any]]:
        figures = [(row.id, row.value, row.replaced_at) for row in table(engine, "figures")]
        return figures, [row.id for row in table(engine, "reports")]

    old = figure(2022, 90, current=False)
    fake.answer = reading(old, figure(2022, 80, filed=2024), figure(2023, 100))
    refresh(client)
    before = everything()
    refresh(client)
    after = everything()
    assert [row[:2] for row in after[0]] == [row[:2] for row in before[0]]
    assert after == before


def test_a_correction_is_shown_and_the_old_value_stays(
    client: TestClient, fake: Fake, engine: Engine
) -> None:
    fake.answer = reading(figure(2022, 90))
    refresh(client)
    fake.answer = reading(figure(2022, 90, current=False), figure(2022, 80, filed=2024))
    refresh(client)
    (year,) = page(client)["years"]
    assert (year["sales"]["value"], year["sales"]["corrected"]) == ("80", True)
    assert [(int(row.value), row.replaced_at is None) for row in table(engine, "figures")] == [
        (90, False),
        (80, True),
    ]


@pytest.mark.parametrize("problem", ["no_contact", "unreachable", "refused", "odd"])
def test_after_a_failure_the_last_figures_stay_with_their_date(
    client: TestClient, fake: Fake, problem: Any
) -> None:
    fake.answer = reading(figure(2023, 100))
    refresh(client)
    before = page(client)
    fake.answer = SourceError(problem, "no")
    assert refresh(client) == problem
    after = page(client)
    assert after["years"] == before["years"]
    assert after["reading"]["read_at"] == before["reading"]["read_at"]
    assert after["reading"]["tried_at"] > before["reading"]["tried_at"]
    assert after["reading"]["problem"] == problem
    fake.answer = reading(figure(2023, 100))
    refresh(client)
    assert page(client)["reading"]["problem"] is None


def test_a_failure_before_any_reading_is_said(client: TestClient, fake: Fake) -> None:
    assert refresh(client) == "unreachable"
    shown = page(client)
    assert (shown["reading"]["read_at"], shown["years"]) == (None, [])


def test_a_failure_half_way_stores_nothing(client: TestClient, fake: Fake, engine: Engine) -> None:
    fake.answer = reading(figure(2022, 90))
    refresh(client)
    names = ("figures", "reports", "report_readings")
    before = [table(engine, name) for name in names]
    # The database refuses the second of these: two current figures for one year.
    fake.answer = reading(figure(2022, 70), figure(2023, 1), figure(2023, 2, filed=2025))
    assert refresh(client) == "odd"
    assert [table(engine, name) for name in names[:2]] == before[:2]
    fake.answer = replace(reading(figure(2023, 1)), company="Example\0")
    assert refresh(client) == "odd"
    assert [table(engine, name) for name in names[:2]] == before[:2]
    (held,), (now,) = before[2], table(engine, names[2])
    assert (now.read_at, now.company_name, now.problem) == (held.read_at, "Example Inc.", "odd")


def test_growth_is_never_across_a_restatement(client: TestClient, fake: Fake) -> None:
    """2021 was restated without a part that was sold, 2020 never was, 2022 and 2023 came after."""
    sold = date(2024, 2, 20)
    fake.answer = reading(
        figure(2020, 100, stated_until=date(2023, 2, 20)),
        figure(2021, 110, current=False, stated_until=date(2023, 2, 20)),
        figure(2021, 95, filed=2024, stated_until=sold),
        figure(2022, 120, current=False, stated_until=date(2023, 2, 20)),
        figure(2022, 99, filed=2024),
        figure(2022, 30, "operating_profit", stated_until=date(2023, 2, 20)),
        figure(2023, 110, filed=2024),
    )
    refresh(client)
    said = {
        year["label"]: (year["sales_growth"]["value"], year["sales_growth"]["why"])
        for year in page(client)["years"]
    }
    assert said["2021"] == (None, "not_comparable")
    assert said["2022"][0] == pytest.approx(4 / 95)
    assert said["2023"][0] == pytest.approx(11 / 99)
    year = page(client)["years"][1]
    assert year["operating_margin"] == {"value": None, "why": "not_comparable"}


def cash(months: int, value: int, filed: date, until: date | None = None, **more: Any) -> Figure:
    """The cash flow of the first months of 2025."""
    ends = {3: date(2025, 3, 31), 6: date(2025, 6, 30), 9: date(2025, 9, 30)}
    one = report(2025)
    one = replace(one, number=f"{one.number[:-6]}{filed:%y%m%d}", form="10-Q", filed_on=filed)
    changes: dict[str, Any] = {
        **{"span": "quarter" if months == 3 else "to_date", "label": f"Q{months // 3} 2025"},
        **{"end": ends[months], "report": one, "stated_until": until or filed, **more},
    }
    return replace(figure(2025, value, "operating_cash_flow"), **changes)


MAY, AUGUST, NOVEMBER = date(2025, 5, 1), date(2025, 8, 1), date(2025, 11, 1)
NEXT_MAY, NEXT_AUGUST = date(2026, 5, 1), date(2026, 8, 1)


@pytest.mark.parametrize(
    ("figures", "second", "third"),
    [
        ([cash(3, 5, MAY), cash(6, 3, AUGUST), cash(9, 10, NOVEMBER)], "-2", "7"),
        # The report between them is not there: nine months without three are two quarters.
        ([cash(3, 5, MAY), cash(9, 10, NOVEMBER)], None, None),
        ([cash(6, 3, AUGUST), cash(9, 10, NOVEMBER)], None, "7"),
        # A year later the first quarter is restated, and the half year is not yet.
        (
            [
                cash(3, 5, MAY, current=False),
                cash(3, 4, NEXT_MAY),
                cash(6, 3, AUGUST),
                cash(9, 10, NOVEMBER),
            ],
            None,
            "7",
        ),
        # Then both are.
        (
            [
                cash(3, 5, MAY, current=False),
                cash(3, 4, NEXT_MAY),
                cash(6, 3, AUGUST, current=False),
                cash(6, 1, NEXT_AUGUST),
                cash(9, 10, NOVEMBER),
            ],
            "-3",
            None,
        ),
        # Only the half year is restated. The next year's report repeats the first quarter.
        (
            [
                cash(3, 5, MAY, NEXT_MAY),
                cash(6, 3, AUGUST, current=False),
                cash(6, 1, NEXT_AUGUST),
            ],
            None,
            None,
        ),
        # The first quarter was amended at once, and only the half year is restated a year later.
        (
            [
                cash(3, 5, MAY, current=False),
                cash(3, 4, date(2025, 6, 10), NEXT_MAY),
                cash(6, 10, AUGUST, current=False),
                cash(6, 1, NEXT_AUGUST),
            ],
            None,
            None,
        ),
        # Only the first quarter is, and the half year is repeated as it was.
        (
            [
                cash(3, 5, MAY, current=False),
                cash(3, -5, NEXT_MAY),
                cash(6, 3, AUGUST, NEXT_AUGUST),
                cash(9, 10, NOVEMBER),
            ],
            None,
            "7",
        ),
        # Neither is: both are only repeated.
        ([cash(3, 5, MAY, NEXT_MAY), cash(6, 3, AUGUST, NEXT_AUGUST)], "-2", None),
    ],
)
def test_a_quarters_cash_flow_from_the_months_before(
    client: TestClient, fake: Fake, figures: list[Figure], second: str | None, third: str | None
) -> None:
    sales = [
        replace(
            cash(months, 50, filed),
            measure="sales",
            span="quarter",
            start=start,
        )
        for months, start, filed in (
            (6, date(2025, 4, 1), AUGUST),
            (9, date(2025, 7, 1), NOVEMBER),
        )
    ]
    fake.answer = reading(figure(2024, 100), *sales, *figures)
    assert refresh(client) is None
    quarters = {one["label"]: one["operating_cash_flow"] for one in page(client)["quarters"]}
    said = [quarters[name] and quarters[name]["value"] for name in ("Q2 2025", "Q3 2025")]
    assert said == [second, third]


def test_an_operating_profit_that_no_report_names(client: TestClient, fake: Fake) -> None:
    fake.answer = reading(
        figure(2023, 100), figure(2023, 35, "profit_before_tax"), figure(2023, -5, "other_income")
    )
    refresh(client)
    (year,) = page(client)["years"]
    assert year["operating_profit"]["value"] == "40"
    parts = [(one["measure"], one["value"]) for one in year["operating_profit"]["calculated_from"]]
    assert parts == [("profit_before_tax", "35"), ("other_income", "-5")]
    assert year["operating_margin"]["value"] == 0.4


def test_a_missing_quarter_keeps_its_place(client: TestClient, fake: Fake) -> None:
    def quarter(label: str, start: date, end: date) -> Figure:
        whole = figure(2025, 5)
        return replace(whole, span="quarter", label=label, start=start, end=end)

    fake.answer = reading(
        quarter("Q3 2026", date(2026, 7, 1), date(2026, 9, 30)),
        quarter("Q1 2026", date(2026, 1, 1), date(2026, 3, 31)),
        quarter("Q3 2025", date(2025, 7, 1), date(2025, 9, 30)),
    )
    refresh(client)
    shown = [(one["label"], one["end"] is None) for one in page(client)["quarters"]]
    assert shown == [("Q3 2026", False), ("Q2 2026", True), ("Q1 2026", False), ("Q3 2025", False)]


def test_an_answer_that_lost_years_is_not_believed(client: TestClient, fake: Fake) -> None:
    fake.answer = reading(figure(2022, 90), figure(2023, 100))
    refresh(client)
    for poorer in (reading(figure(2022, 90)), Reading("Example Inc.", "none", (), ())):
        fake.answer = poorer
        assert refresh(client) == "odd"
        assert [year["label"] for year in page(client)["years"]] == ["2023", "2022"]


def test_a_change_to_another_taxonomy_hides_the_old_figures(
    client: TestClient, fake: Fake, engine: Engine
) -> None:
    fake.answer = reading(figure(2022, 90))
    refresh(client)
    fake.answer = Reading("Example Inc.", "unsupported", (report(2024),), ())
    assert refresh(client) is None
    shown = page(client)
    assert (shown["reading"]["coverage"], shown["years"]) == ("unsupported", [])
    assert len(table(engine, "figures")) == 1


def test_another_sec_id_on_the_list_starts_anew(
    client: TestClient, fake: Fake, engine: Engine
) -> None:
    fake.answer = reading(figure(2023, 100))
    refresh(client)
    with Session(engine) as session, session.begin():
        take_in(session, [APPLE.model_copy(update={"sec_id": 5})])
    shown = page(client)
    assert (shown["reading"], shown["years"], shown["latest_reports"]) == (None, [], [])
    fake.answer = reading(figure(2020, 7))
    assert refresh(client) is None
    assert [year["label"] for year in page(client)["years"]] == ["2020"]


def test_what_is_missing_is_said(client: TestClient, fake: Fake) -> None:
    fake.answer = reading(
        figure(2023, 50),
        figure(2023, 5, "operating_profit"),
        figure(2022, 0),
        figure(2022, 5, "operating_profit"),
        figure(2020, -3, "operating_profit"),
    )
    refresh(client)
    years = {year["label"]: year for year in page(client)["years"]}
    assert list(years) == ["2023", "2022", "2021", "2020"]
    said = {
        label: (year["sales_growth"]["why"], year["operating_margin"]["why"])
        for label, year in years.items()
    }
    assert said == {
        "2023": ("not_meaningful", None),  # grew from zero
        "2022": ("not_meaningful", "not_meaningful"),  # no year before; no sales
        "2021": ("missing", "missing"),  # no report gave anything
        "2020": ("missing", "missing"),
    }
    assert years["2021"]["net_profit"] is None


def test_a_newer_report_without_figures_is_named(client: TestClient, fake: Fake) -> None:
    whole = reading(figure(2022, 90))
    fake.answer = replace(whole, reports=(report(2024), *whole.reports))
    refresh(client)
    assert [one["filed_on"] for one in page(client)["without_figures"]] == ["2024-02-20"]


def test_a_limited_company_and_an_unknown_one(client: TestClient) -> None:
    assert page(client, "BEZQ.TA")["reports"] == "none"
    assert client.post("/companies/BEZQ.TA/refresh").status_code == 409
    assert client.get("/companies/NONE").json()["error"]["code"] == "not_found"


def test_the_whole_list(client: TestClient, fake: Fake, capsys: pytest.CaptureFixture[str]) -> None:
    def ask(method: str, path: str) -> Any:
        return client.request(method, path).raise_for_status().json()

    def run() -> tuple[bool, str]:
        return refresh_reports(ask, ask("GET", "/companies")), capsys.readouterr().out

    fake.answer = SAMPLES.read(320193)
    good, said = run()
    assert good
    assert said.splitlines() == [
        "AAPL: updated",
        "AAPL report text: updated",
        "AAPL announcements: updated, 0 new",
        "BEZQ.TA: limited, it files no reports with the SEC",
    ]
    fake.answer = SourceError("unreachable", "")
    good, said = run()
    assert not good
    assert "AAPL: the SEC did not answer in time; the last figures stay" in said
    fake.answer = SourceError("no_contact", "")
    good, said = run()
    assert not good
    assert "SEC_CONTACT=" in said
