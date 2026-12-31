"""Which value is the figure of a year. The answers here are invented, in the SEC's shape."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from floor.core.settings import Settings
from floor.sources.company_reports import Figure, Reading, SourceError
from floor.sources.sec import SampleReports
from floor.sources.sec_answers import reading_of

SALES = "Revenues"
SALES_TO_CUSTOMERS = "RevenueFromContractWithCustomerExcludingAssessedTax"
SAMPLES = Path(__file__).parent / "samples"


def row(start: str, end: str, value: Any, filed: str, form: str = "10-K", **more: Any) -> Any:
    number = f"0000000001-{filed[2:4]}-{filed[5:7]}{filed[8:]}00"
    fy = int(filed[:4]) - 1
    return {
        **{"start": start, "end": end, "val": value, "accn": number, "fy": fy},
        **{"form": form, "filed": filed, **more},
    }


def year(which: int, value: Any, filed: int | None = None, **more: Any) -> Any:
    """A calendar year, by default from the report of the next February."""
    return row(f"{which}-01-01", f"{which}-12-31", value, f"{filed or which + 1}-02-20", **more)


def read(
    rows: dict[str, list[Any]],
    unit: str = "USD",
    taxonomy: str = "us-gaap",
    more: dict[str, Any] | None = None,
) -> Reading:
    facts = {
        "cik": 1,
        "entityName": "Example",
        "facts": {
            taxonomy: {name: {"units": {unit: some}} for name, some in rows.items()},
            **(more or {}),
        },
    }
    empty: dict[str, list[str]] = {
        name: []
        for name in ("accessionNumber", "form", "filingDate", "reportDate", "primaryDocument")
    }
    submissions = {"cik": 1, "name": "Example", "filings": {"recent": empty}}
    return reading_of(1, json.dumps(facts).encode(), json.dumps(submissions).encode(), 6, 12)


def shown(reading: Reading, measure: str = "sales", span: str = "year") -> dict[str, int]:
    found = [
        figure
        for figure in reading.figures
        if figure.current and (figure.measure, figure.span) == (measure, span)
    ]
    assert len({figure.end for figure in found}) == len(found)
    return {figure.label: int(figure.value) for figure in found}


def test_a_changed_name_leaves_no_gap_and_no_year_twice() -> None:
    reading = read(
        {
            "SalesRevenueNet": [year(2019, 10), year(2020, 11)],
            SALES_TO_CUSTOMERS: [year(2020, 11, filed=2022), year(2021, 12), year(2022, 13)],
            SALES: [year(2022, 13, filed=2024), year(2023, 14)],
        }
    )
    assert shown(reading) == {"2023": 14, "2022": 13, "2021": 12, "2020": 11, "2019": 10}


def test_a_name_that_was_once_only_a_part_is_never_used_for_the_whole() -> None:
    reading = read({SALES: [year(2023, 100)], SALES_TO_CUSTOMERS: [year(2022, 70), year(2023, 80)]})
    assert shown(reading) == {"2023": 100}


M = 1_000_000


def test_a_total_under_another_name_counts_and_the_part_beside_it_does_not() -> None:
    """Seen at power companies: the total has a name of its own."""
    total = "RegulatedAndUnregulatedOperatingRevenue"
    both = {total: [year(2023, 110)], SALES_TO_CUSTOMERS: [year(2023, 100)]}
    assert shown(read(both)) == {"2023": 110}


def test_a_larger_total_we_do_not_know_leaves_sales_missing() -> None:
    some = {"RevenuesFromSomethingNew": [year(2023, 110)], SALES_TO_CUSTOMERS: [year(2023, 100)]}
    assert shown(read(some)) == {}


@pytest.mark.parametrize(
    ("costs", "profit"),
    [
        ("CostsAndExpenses", "OperatingIncomeLoss"),
        (
            "CostsAndExpenses",
            "IncomeLossFromContinuingOperationsBeforeIncomeTaxes"
            "ExtraordinaryItemsNoncontrollingInterest",
        ),
        ("CostOfRevenue", "GrossProfit"),
    ],
)
@pytest.mark.parametrize(
    ("total", "to_customers", "right"),
    [
        (80 * M, 100 * M, 80),  # losses on hedges make all sales smaller
        (60 * M, 100 * M, 100),  # the "total" is something else
    ],
)
def test_the_reports_own_sums_decide_between_two_values(
    costs: str, profit: str, total: int, to_customers: int, right: int
) -> None:
    reading = read(
        {
            SALES: [year(2023, total)],
            SALES_TO_CUSTOMERS: [year(2023, to_customers)],
            costs: [year(2023, (right - 30) * M)],
            profit: [year(2023, 30 * M)],
        }
    )
    assert shown(reading) == {"2023": right * M}


def test_a_total_below_the_sales_to_customers_is_unclear_when_nothing_decides() -> None:
    both = {SALES: [year(2023, 80)], SALES_TO_CUSTOMERS: [year(2023, 100)]}
    assert shown(read(both)) == {}


def test_a_name_that_was_only_a_part_does_not_stand_alone_in_another_year() -> None:
    reading = read(
        {SALES: [year(2023, 110)], SALES_TO_CUSTOMERS: [year(2023, 100), year(2022, 90)]}
    )
    assert shown(reading) == {"2023": 110}


def test_a_later_report_with_only_the_profit_of_all_owners_changes_nothing() -> None:
    """In one report the two are equal, in another the minority owners have a part."""
    reading = read(
        {
            "NetIncomeLoss": [year(2021, 40), year(2022, 50), year(2023, 60)],
            "ProfitLoss": [year(2021, 40), year(2022, 50), year(2023, 63), year(2023, 63, 2025)],
            "NetIncomeLossAttributableToNoncontrollingInterest": [year(2023, 3)],
        }
    )
    assert shown(reading, "net_profit") == {"2023": 60, "2022": 50, "2021": 40}


def test_a_correction_replaces_the_older_value_and_keeps_it() -> None:
    reading = read({SALES: [year(2022, 100), year(2022, 90, filed=2024), year(2023, 120)]})
    assert shown(reading) == {"2023": 120, "2022": 90}
    old = [figure for figure in reading.figures if not figure.current]
    assert [(figure.label, figure.value, figure.report.filed_on) for figure in old] == [
        ("2022", Decimal(100), date(2023, 2, 20))
    ]


def test_a_correction_under_another_name_counts_too() -> None:
    reading = read(
        {
            SALES: [year(2021, 80), year(2022, 100)],
            SALES_TO_CUSTOMERS: [year(2021, 80, filed=2024), year(2022, 90, filed=2024)],
        }
    )
    assert shown(reading) == {"2022": 90, "2021": 80}


@pytest.mark.parametrize(
    ("rows", "measure", "expected"),
    [
        # No report has both names, and no year has the same value under both.
        ({SALES: [year(2021, 110)], SALES_TO_CUSTOMERS: [year(2022, 30)]}, "sales", {"2021": 110}),
        (
            {SALES_TO_CUSTOMERS: [year(2022, 20)], "RevenuesNetOfInterestExpense": [year(2022, 9)]},
            *("sales", {"2022": 20}),
        ),
        (
            {SALES_TO_CUSTOMERS: [year(2022, 9)], "RevenuesNetOfInterestExpense": [year(2022, 20)]},
            *("sales", {}),
        ),
        (
            {
                "ProfitLoss": [year(2021, 8), year(2022, 15)],
                "NetIncomeLossAttributableToNoncontrollingInterest": [year(2022, 4)],
            },
            *("net_profit", {"2021": 8}),
        ),
    ],
)
def test_a_part_without_proof_is_missing(
    rows: dict[str, list[Any]], measure: str, expected: dict[str, int]
) -> None:
    assert shown(read(rows), measure) == expected


def test_an_unchanged_figure_links_to_the_report_of_its_own_year() -> None:
    reading = read({SALES: [year(2022, 100, filed=2025), year(2022, 100), year(2023, 1)]})
    (figure,) = [figure for figure in reading.figures if figure.label == "2022"]
    assert figure.report.filed_on == date(2023, 2, 20)
    assert figure.report.url == (
        "https://www.sec.gov/Archives/edgar/data/1/000000000123022000/"
        "0000000001-23-022000-index.htm"
    )


@pytest.mark.parametrize(
    ("first", "later", "stays"),
    [
        (45_042_700_000, 45_043_000_000, 45_042_700_000),  # rounded to millions
        (45_042_000_000, 45_043_000_000, 45_043_000_000),  # a million more is a correction
        (2_600_000, 3_000_000, 3_000_000),  # too much of a small figure to be rounding
    ],
)
def test_rounding_is_not_a_correction(first: int, later: int, stays: int) -> None:
    reading = read({SALES: [year(2022, first), year(2022, later, filed=2024)]})
    assert shown(reading) == {"2022": stays}


def test_two_values_in_one_report_are_unclear_so_the_figure_is_missing() -> None:
    reading = read({SALES: [year(2022, 1), year(2023, 5), year(2023, 6)]})
    assert shown(reading) == {"2022": 1}
    later = read({SALES: [year(2022, 1), year(2022, 5, filed=2024), year(2022, 6, filed=2024)]})
    assert shown(later) == {}  # not the older value, which may be the wrong one


def test_only_years_are_years_and_only_quarters_are_quarters() -> None:
    quarterly = {"form": "10-Q"}
    reading = read(
        {
            SALES: [
                year(2023, 400),
                row("2023-10-01", "2023-12-31", 15, "2024-02-20"),  # a part, in an annual report
                row("2024-01-01", "2024-03-31", 110, "2024-05-01", **quarterly),
                row("2024-04-01", "2024-06-30", 120, "2024-08-01", **quarterly),
                row("2024-01-01", "2024-06-30", 230, "2024-08-01", **quarterly),
                row("2023-07-01", "2024-06-30", 430, "2024-08-01", **quarterly),  # last 12 months
            ]
        }
    )
    assert shown(reading) == {"2023": 400}
    assert shown(reading, span="quarter") == {"Q2 2024": 120, "Q1 2024": 110}


@pytest.mark.parametrize(
    ("ends", "said", "labels"),
    [
        (["2025-09-27", "2024-09-28"], [2025, 2024], ["2025", "2024"]),
        (["2026-01-31", "2025-01-31"], [2026, 2025], ["2026", "2025"]),  # named by its end
        (["2026-01-31", "2025-02-01"], [2025, 2024], ["2025", "2024"]),  # named by its start
        (["2023-12-31", "2023-01-01"], [2023, 2022], ["2023", "2022"]),  # 52 and 53 weeks
        (["2025-09-27", "2024-09-28", "2023-09-30"], [2025, 2025, 2023], ["2025", "2024", "2023"]),
        (["2023-12-31", "2023-01-01"], [None, None], ["2023", "2022"]),
    ],
)
def test_years_have_the_companys_own_names(
    ends: list[str], said: list[int | None], labels: list[str]
) -> None:
    rows = []
    for end, fy in zip(ends, said, strict=True):
        last = date.fromisoformat(end)
        start = date.fromordinal(last.toordinal() - 363).isoformat()
        filed = date.fromordinal(last.toordinal() + 40).isoformat()
        rows.append(row(start, end, 1, filed, fy=fy))
    assert list(shown(read({SALES: rows}))) == labels


@pytest.mark.parametrize(
    ("ends", "said", "labels"),
    [
        (
            ["2024-12-31", "2023-12-31", "2022-06-30", "2021-06-30"],
            [2024, 2023, 2022, 2021],
            ["2024", "2023", "2022", "2021"],
        ),
        (
            ["2022-06-30", "2021-06-30", "2019-12-31"],
            [2022, 2021, 2019],
            ["2022", "2021", "2019"],
        ),
    ],
)
def test_a_company_can_move_the_end_of_its_year(
    ends: list[str], said: list[int], labels: list[str]
) -> None:
    test_years_have_the_companys_own_names(ends, list(said), labels)


def test_quarters_follow_the_companys_year() -> None:
    reading = read(
        {
            SALES: [
                row("2024-09-29", "2025-09-27", 4, "2025-10-31", fy=2025),
                row("2025-09-28", "2025-12-27", 1, "2026-01-30", form="10-Q", fy=2026),
                row("2025-12-28", "2026-03-28", 2, "2026-05-01", form="10-Q", fy=2026),
                row("2025-03-30", "2025-06-28", 3, "2025-08-01", form="10-Q", fy=2025),
            ]
        }
    )
    assert shown(reading, span="quarter") == {"Q2 2026": 2, "Q1 2026": 1, "Q3 2025": 3}


def test_profit_for_the_shareholders_comes_before_profit_with_minorities() -> None:
    reading = read(
        {"NetIncomeLoss": [year(2023, -5)], "ProfitLoss": [year(2023, -4), year(2022, 3)]}
    )
    assert shown(reading, "net_profit") == {"2023": -5}


def test_the_currency_is_the_reports_own() -> None:
    assert {figure.currency for figure in read({SALES: [year(2023, 5)]}, "ILS").figures} == {"ILS"}
    both = {SALES: {"units": {"ILS": [year(2023, 37)], "USD": [year(2023, 10)]}}}
    profit = {"NetIncomeLoss": {"units": {"ILS": [year(2023, 4)]}}}
    facts = {"cik": 1, "entityName": "Example", "facts": {"us-gaap": {**both, **profit}}}
    reading = reading_of(1, json.dumps(facts).encode(), submissions(), 6, 12)
    assert {(figure.value, figure.currency) for figure in reading.figures} == {
        (Decimal(37), "ILS"),
        (Decimal(4), "ILS"),
    }


def submissions(**changes: Any) -> bytes:
    columns: dict[str, list[str]] = {
        "accessionNumber": ["0000000001-24-000001"],
        "form": ["10-K"],
        "filingDate": ["2024-02-20"],
        "reportDate": ["2023-12-31"],
        "primaryDocument": ["report.htm"],
    }
    return json.dumps(
        {"cik": 1, "name": "Example", "filings": {"recent": {**columns, **changes}}}
    ).encode()


def test_another_accounting_taxonomy_is_said_and_not_shown_as_old_figures() -> None:
    assert read({"Revenue": [year(2023, 5)]}, taxonomy="ifrs-full").coverage == "unsupported"
    changed = read(
        {SALES: [year(2018, 5)]},
        more={"ifrs-full": {"Revenue": {"units": {"USD": [year(2023, 7, form="20-F")]}}}},
    )
    assert (changed.coverage, changed.figures) == ("unsupported", ())


def test_a_company_without_figures() -> None:
    assert reading_of(1, None, submissions(), 6, 12).coverage == "none"
    assert read({}).coverage == "none"
    assert read({SALES: [year(2023, 5, form="8-K")]}).coverage == "none"


@pytest.mark.parametrize(
    ("facts", "about"),
    [
        (b"<html>", submissions()),
        (b'{"cik": 1}', submissions()),
        (b'{"cik": 2, "entityName": "Other", "facts": {}}', submissions()),
        (None, b""),
        (None, submissions().replace(b'"cik": 1', b'"cik": 2')),
        (None, submissions(form=[])),
        (None, submissions(accessionNumber=["../../elsewhere"])),
        (None, submissions(reportDate=["soon"])),
        (
            json.dumps(
                {
                    **{"cik": 1, "entityName": "Example"},
                    "facts": {"us-gaap": {SALES: {"units": {"USD": [year(2023, "much")]}}}},
                }
            ).encode(),
            submissions(),
        ),
    ],
)
def test_an_odd_answer_is_refused_whole(facts: bytes | None, about: bytes) -> None:
    with pytest.raises(SourceError) as caught:
        reading_of(1, facts, about, 6, 12)
    assert caught.value.problem == "odd"


@pytest.mark.parametrize("document", ["../../../x.htm", "javascript:alert(1)", "a b.htm", "", "x"])
def test_a_link_is_always_the_secs_own(document: str) -> None:
    (report,) = reading_of(1, None, submissions(primaryDocument=[document]), 6, 12).reports
    assert report.url == (
        "https://www.sec.gov/Archives/edgar/data/1/000000000124000001/"
        "0000000001-24-000001-index.htm"
    )


# --- Figures that ours are calculated from

CASH = "NetCashProvidedByUsedInOperatingActivities"
BEFORE_TAX = (
    "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest"
)
OTHER = "NonoperatingIncomeExpense"
STATEMENT = {  # 100 - 30 - 20 - 10 = 40, and 35 - (-5) = 40
    SALES: 100,
    "CostOfRevenue": 30,
    "ResearchAndDevelopmentExpense": 20,
    "SellingGeneralAndAdministrativeExpense": 10,
    BEFORE_TAX: 35,
    OTHER: -5,
}


def test_cash_flow_since_the_start_of_the_year_is_kept_apart() -> None:
    def cash(start: str, end: str, value: int, filed: str = "2024-11-01") -> Any:
        return row(start, end, value, filed, "10-Q")

    reading = read(
        {
            SALES: [
                year(2023, 100),
                row("2024-01-01", "2024-03-31", 20, "2024-05-01", "10-Q"),
                row("2024-04-01", "2024-06-30", 21, "2024-08-01", "10-Q"),
                row("2024-07-01", "2024-09-30", 22, "2024-11-01", "10-Q"),
            ],
            CASH: [
                cash("2024-01-01", "2024-03-31", 5, "2024-05-01"),
                cash("2024-01-01", "2024-06-30", 12, "2024-08-01"),
                cash("2024-01-01", "2024-09-30", 25),
                cash("2024-04-01", "2024-09-30", 999),  # the last six months
                cash("2023-10-01", "2024-09-30", 999),  # the last twelve
            ],
        }
    )
    assert shown(reading, "operating_cash_flow", "quarter") == {"Q1 2024": 5}
    assert shown(reading, "operating_cash_flow", "to_date") == {"Q2 2024": 12, "Q3 2024": 25}
    assert shown(reading, "sales", "to_date") == {}


def statement(**changes: int | None) -> dict[str, list[Any]]:
    names = {"sales": SALES, "before_tax": BEFORE_TAX, "other": OTHER}
    values = STATEMENT | {names.get(name, name): value for name, value in changes.items()}
    return {
        name: [year(2023, value * 1_000_000)] for name, value in values.items() if value is not None
    }


def test_the_parts_of_an_operating_profit_need_the_costs_as_proof() -> None:
    reading = read(statement())
    assert shown(reading, "profit_before_tax") == {"2023": 35_000_000}
    assert shown(reading, "other_income") == {"2023": -5_000_000}
    assert shown(reading, "operating_profit") == {}


@pytest.mark.parametrize(
    "changes",
    [
        {"InterestExpense": 8, "before_tax": 27},  # interest stands between them
        {"InterestExpense": 1, "before_tax": 34},  # also a little of it
        {"RestructuringCharges": 4},  # a cost that is already in another line, or in none
        {"other": None},
        {"before_tax": None},
        {"ResearchAndDevelopmentExpense": None, "SellingGeneralAndAdministrativeExpense": None},
        {"OperatingIncomeLoss": 41},  # the company's own word counts
    ],
)
def test_without_that_proof_there_are_no_parts(changes: dict[str, int | None]) -> None:
    reading = read(statement(**changes))
    assert shown(reading, "profit_before_tax") == shown(reading, "other_income") == {}


def test_a_later_report_in_round_millions_is_no_other_profit() -> None:
    """Both parts come from one report. Taken from two, they give 40.8 or 40.1."""
    rows = {
        name: [year(2023, int(value * 1_000_000))]
        for name, value in (STATEMENT | {SALES: 100.4, BEFORE_TAX: 35.4, OTHER: -5.0}).items()
    }
    for name, value in {**STATEMENT, OTHER: -4.7, BEFORE_TAX: 35.7}.items():
        rows[name].append(year(2023, int(value * 1_000_000), 2025))
    rows[SALES][-1]["val"] = 100_400_000
    reading = read(rows)
    kept = [one for one in reading.figures if one.measure in ("profit_before_tax", "other_income")]
    assert [(int(one.value), one.current) for one in kept] == [
        (35_400_000, True),
        (-5_000_000, True),
    ]
    assert len({one.report.number for one in kept}) == 1


def test_a_later_report_that_moves_an_amount_without_proof_leaves_it_missing() -> None:
    rows = statement()
    rows[OTHER].append(year(2023, -9_000_000, 2025))
    reading = read(rows)
    assert shown(reading, "profit_before_tax") == shown(reading, "other_income") == {}
    # A later report that only repeats the same profit changes nothing.
    rows = statement()
    rows[BEFORE_TAX].append(year(2023, 35_000_000, 2025))
    assert shown(read(rows), "other_income") == {"2023": -5_000_000}


# --- The profit per share


def per_share(
    *rows: Any, name: str = "EarningsPerShareDiluted", shares: Any = ()
) -> dict[str, str]:
    facts = {name: {"units": {"USD/shares": list(rows), "EUR/shares": [year(2023, 9)]}}}
    if shares:
        facts["WeightedAverageNumberOfDilutedSharesOutstanding"] = {"units": {"shares": shares}}
    profits = {"NetIncomeLoss": {"units": {"USD": [year(n, 500 * M) for n in (2022, 2023)]}}}
    found = read({}, more={"us-gaap": profits | facts})
    return {
        f"{one.label}{'' if one.current else ' before'}": str(one.value)
        for one in found.figures
        if one.measure == "profit_per_share"
    }


def test_the_profit_per_share_keeps_each_value_that_a_report_gave() -> None:
    rows = (year(2022, 9.8), year(2022, 0.98, 2024), year(2023, 1.25))
    assert per_share(*rows) == {"2023": "1.25", "2022": "0.98", "2022 before": "9.8"}
    assert per_share(*rows, name="EarningsPerShareBasicAndDiluted") == per_share(*rows)
    # Without diluted there is none: the profit that a company would show without its options.
    assert per_share(*rows, name="EarningsPerShareBasic") == {}
    assert per_share(row("2023-10-01", "2023-12-31", 0.4, "2024-02-20")) == {}


def test_a_profit_per_share_that_its_own_report_contradicts_is_missing() -> None:
    """Seen: a thousand times too large. And beside a right one, shares counted in thousands."""
    assert per_share(year(2023, 5000), shares=[year(2023, 100 * M)]) == {}
    assert per_share(year(2023, 5), shares=[year(2023, 100 * M)]) == {"2023": "5"}
    assert per_share(year(2023, 5), shares=[year(2023, 100_000)]) == {"2023": "5"}
    assert per_share(year(2023, 4), year(2023, 5)) == {}  # two values in one report


def test_the_profit_per_share_never_decides_which_years_there_are() -> None:
    more = {"EarningsPerShareDiluted": {"units": {"USD/shares": [year(2024, 2)]}}}
    profits = {"NetIncomeLoss": {"units": {"USD": [year(2023, 500)]}}}
    reading = read({}, more={"us-gaap": profits | more})
    assert {figure.label for figure in reading.figures} == {"2023"}


# --- Short cuts of the SEC's real answers


@pytest.mark.parametrize(
    ("sec_id", "labels", "sales", "profit"),
    [
        (320193, ["2026", "2025", "2024", "2023", "2022"], 416_161, 112_010),
        (21344, ["2025", "2024", "2023", "2022", "2021"], 47_061, 10_631),
        (928876, ["2025", "2024", "2023", "2022", "2021"], 1_436.122, 207.864),
    ],
)
def test_real_answers(sec_id: int, labels: list[str], sales: float, profit: float) -> None:
    reading = SampleReports(SAMPLES, Settings()).read(sec_id)
    by_measure: dict[str, list[Figure]] = {}
    for figure in reading.figures:
        if figure.span == "year" and figure.current:
            by_measure.setdefault(figure.measure, []).append(figure)
    # No report of these lacks an operating profit, so no parts of one are kept.
    assert len(by_measure) == 5
    for figures in by_measure.values():
        assert [figure.label for figure in figures][:5] == labels
        assert all(figure.report.form in ("10-K", "20-F") for figure in figures)
    assert float(by_measure["sales"][1].value) == sales * 1_000_000
    assert float(by_measure["net_profit"][1].value) == profit * 1_000_000
    to_date = any(figure.span == "to_date" for figure in reading.figures)
    has_quarters = any(figure.span == "quarter" for figure in reading.figures)
    assert has_quarters == to_date == (sec_id != 928876)
