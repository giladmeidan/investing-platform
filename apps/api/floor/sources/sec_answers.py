"""Turns the SEC's two answers about a company into a Reading. Pure: no network, no database.

The SEC lists every value every report ever stated, under the name the company gave it. The same
year comes back in later reports, years and quarters are mixed, and names change. The rules here
decide which value is the year's figure. When they cannot decide, the figure is missing.
"""

from __future__ import annotations

import json
import logging
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated, Any, NamedTuple

from pydantic import BaseModel, Field, ValidationError

from floor.sources.company_reports import (
    Coverage,
    Figure,
    Measure,
    Reading,
    Report,
    SourceError,
    Span,
)

log = logging.getLogger("floor.sources.sec")

ANNUAL_FORMS = {"10-K", "10-K/A", "10-KT", "10-KT/A", "20-F", "20-F/A", "40-F", "40-F/A"}
QUARTERLY_FORMS = {"10-Q", "10-Q/A", "10-QT", "10-QT/A"}
FORMS = ANNUAL_FORMS | QUARTERLY_FORMS

# The names a figure can have, the better one first.
NAMES: dict[Measure, tuple[str, ...]] = {
    "sales": (
        "Revenues",
        "RegulatedAndUnregulatedOperatingRevenue",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        "SalesRevenueNet",
    ),
    "operating_profit": ("OperatingIncomeLoss",),
    # The shareholders' part first. ProfitLoss also holds the part of minority owners.
    "net_profit": ("NetIncomeLoss", "ProfitLoss"),
    "operating_cash_flow": ("NetCashProvidedByUsedInOperatingActivities",),
}
# These name all sales. The others name sales to customers, which can be all or only a part.
TOTALS = NAMES["sales"][:2]
NET_PROFIT = NAMES["net_profit"][0]
WITH_TAX = "RevenueFromContractWithCustomerIncludingAssessedTax"  # may be more than all sales

# The profit of one share, counting the shares that options and such can still become. A company
# without any gives one name for both ways of counting. Never what is left after the parts it sold.
PER_SHARE = ("EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted")
SHARES = "WeightedAverageNumberOfDilutedSharesOutstanding"
# Times its shares, it gives the net profit. Seen: one a thousand times too large. A larger part
# for owners of other shares moves it a little, and a number of shares in thousands makes it small.
TOO_LARGE = 5

# Never shown, but they tell which value is the whole.
MINORITIES = "NetIncomeLossAttributableToNoncontrollingInterest"
BEFORE_TAX = "IncomeLossFromContinuingOperationsBeforeIncomeTaxes"
SUMS = (  # each pair adds up to all sales, in the reports where it does
    *(
        (costs, f"{BEFORE_TAX}{rest}")
        for costs in ("CostsAndExpenses", "OperatingExpenses")
        for rest in (
            "ExtraordinaryItemsNoncontrollingInterest",
            "MinorityInterestAndIncomeLossFromEquityMethodInvestments",
        )
    ),
    ("CostsAndExpenses", "OperatingIncomeLoss"),
    ("OperatingExpenses", "OperatingIncomeLoss"),
    ("CostOfRevenue", "GrossProfit"),
    ("CostOfGoodsAndServicesSold", "GrossProfit"),
)
# Any other name with "Revenue" can be a total we do not know, except these.
NOT_A_TOTAL = re.compile(r"Cost|ProForma|EquityMethod|AssessedTax$|ExciseTax")

# For a company that names no operating profit: what comes after it on the way to the profit
# before tax, and the costs before it. Of each line, the first name that a report uses.
OTHER_INCOME = "NonoperatingIncomeExpense"
COSTS = (
    ("CostOfGoodsAndServicesSold", "CostOfRevenue"),
    (
        "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost",
        "ResearchAndDevelopmentExpense",
    ),
    ("SellingGeneralAndAdministrativeExpense",),
    (
        "ResearchAndDevelopmentAssetAcquiredOtherThanThroughBusinessCombinationWrittenOff",
        "ResearchAndDevelopmentInProcess",
    ),
    (
        "RestructuringSettlementAndImpairmentProvisions",
        "RestructuringCharges",
        "AssetImpairmentCharges",
    ),
)

# In days. Some companies use years of 52 or 53 weeks, and quarters of 12 to 16 weeks.
LENGTH: dict[Span, tuple[int, int]] = {
    "year": (350, 380),
    "quarter": (80, 120),
    "to_date": (160, 300),
}
SAME_PERIOD = timedelta(days=7)
OWN_REPORT = timedelta(days=300)  # a report about a year comes out within this time
QUARTER_DAYS = 365.25 / 4


# --- The shape of the answers. Only the parts we use.


class Row(BaseModel):
    start: date | None = None  # a balance has none
    end: date
    val: Decimal
    accn: str
    form: str
    filed: date
    fy: int | None = None  # the financial year of the report, not of the value


class Concept(BaseModel):
    units: dict[str, list[Row]]


class Facts(BaseModel):
    cik: int
    entityName: str
    facts: dict[str, dict[str, Any]]


class Filings(BaseModel):
    accessionNumber: list[Annotated[str, Field(pattern=r"^\d{10}-\d{2}-\d{6}$")]]
    form: list[str]
    filingDate: list[date]
    reportDate: list[str]
    primaryDocument: list[str]


class FilingsPart(BaseModel):
    recent: Filings


class Submissions(BaseModel):
    cik: int
    name: str
    filings: FilingsPart


def parsed[Model: BaseModel](model: type[Model], text: bytes, what: str) -> Model:
    try:
        # Decimal, so that no value is ever rounded on the way in.
        return model.model_validate(json.loads(text, parse_float=Decimal))
    except ValidationError as error:
        where = [".".join(map(str, one["loc"])) for one in error.errors()[:3]]
        raise SourceError("odd", f"{what}: unexpected {', '.join(where)}") from None
    except (ValueError, RecursionError):
        raise SourceError("odd", f"{what}: not JSON") from None


# --- Reports


def report_url(sec_id: int, number: str, document: str = "") -> str:
    """The report itself, or the SEC's page about it when the name of the document is unknown."""
    folder = f"https://www.sec.gov/Archives/edgar/data/{sec_id}/{number.replace('-', '')}"
    if re.fullmatch(r"[\w-][\w.-]*\.html?", document, re.ASCII):
        return f"{folder}/{document}"
    return f"{folder}/{number}-index.htm"


def reports_of(sec_id: int, answer: Submissions) -> dict[str, Report]:
    """The annual and quarterly reports, newest first."""
    filings = answer.filings.recent
    columns = (
        filings.accessionNumber,
        filings.form,
        filings.filingDate,
        filings.reportDate,
        filings.primaryDocument,
    )
    if len({len(column) for column in columns}) != 1:
        raise SourceError("odd", "submissions: columns of different length")
    found = []
    for number, form, filed_on, period_end, document in zip(*columns, strict=True):
        if form not in FORMS:
            continue
        try:
            end = date.fromisoformat(period_end) if period_end else None
        except ValueError:
            raise SourceError("odd", f"submissions: report date of {number}") from None
        found.append(Report(number, form, filed_on, end, report_url(sec_id, number, document)))
    found.sort(key=lambda report: (report.filed_on, report.number), reverse=True)
    return {report.number: report for report in found}


# --- Periods


type Period = tuple[date, date]
type Rows = dict[str, list[Row]]  # by the SEC's name of the figure


def in_span(row: Row, span: Span) -> bool:
    if row.start is None or not row.start < row.end <= row.filed:
        return False
    shortest, longest = LENGTH[span]
    # Some quarterly reports also state the last twelve months, and some annual ones a part of
    # the sales of their last quarter. Neither is the figure of that year or quarter.
    forms = ANNUAL_FORMS if span == "year" else QUARTERLY_FORMS
    return shortest <= (row.end - row.start).days <= longest and row.form in forms


def without_side_quarters(rows: list[Row]) -> list[Row]:
    """Only quarters that a quarterly report is about. The fourth has none: it is in the year."""
    about: dict[str, date] = {}
    for row in rows:
        about[row.accn] = max(row.end, about.get(row.accn, row.end))
    ends = set(about.values())
    return [row for row in rows if row.end in ends]


def periods_of(rows: Iterable[Row], span: Span, keep: int) -> list[Period]:
    """The latest periods, newest first. None overlaps another, so no year is there twice."""
    seen = Counter((row.end, row.start) for row in rows if row.start and in_span(row, span))
    periods: list[Period] = []
    for end, start in sorted(seen, reverse=True):
        if periods and end > periods[-1][0] + SAME_PERIOD:
            continue  # the same period with a slightly different date, or one that overlaps
        # Reports sometimes differ by a day or so. The dates used most are the right ones.
        same = [one for one in seen if end - SAME_PERIOD <= one[0] <= end]
        end, start = max(same, key=lambda one: (seen[one], one))
        periods.append((start, end))
        if len(periods) == keep:
            break
    return periods


def is_same(row: Row, period: Period) -> bool:
    return abs(row.end - period[1]) <= SAME_PERIOD


def fits(row: Row, period: Period) -> bool:
    return (
        is_same(row, period) and row.start is not None and abs(row.start - period[0]) <= SAME_PERIOD
    )


def to_date_of(rows: Iterable[Row], quarters: list[Period], years: list[Period]) -> list[Period]:
    """For each quarter, the time from the start of its financial year to its end, if the
    reports give a figure for that. A first quarter has none: it is that time itself."""
    seen = Counter(
        (row.start, row.end) for row in rows if row.start is not None and in_span(row, "to_date")
    )
    begins = {start for start, _ in years} | {end + timedelta(days=1) for _, end in years}
    found = []
    for quarter in quarters:
        fitting = [
            (start, end)
            for start, end in seen
            if abs(end - quarter[1]) <= SAME_PERIOD
            and any(abs(start - one) <= SAME_PERIOD for one in begins)
        ]
        if fitting:
            found.append(max(fitting, key=lambda one: (seen[one], one)))
    return found


# --- The company's own names for its years


def year_position(day: date) -> float:
    return day.year + (day.timetuple().tm_yday - 1) / 365.25


def labels_of(years: list[Period], rows: Iterable[Row]) -> dict[date, int]:
    """The financial year of each period, as the company counts them.

    A year that ends in January 2026 is 2025 for some companies and 2026 for others. Only the
    report about that year says which. One report with a wrong year is outvoted by those about
    other years with the same last day. A company that moved its last day counts anew.
    """
    ends = [end for _, end in years]
    newest_in_report: dict[str, Row] = {}
    for row in rows:
        if in_span(row, "year") and row.fy is not None:
            held = newest_in_report.get(row.accn)
            if held is None or row.end > held.end:
                newest_in_report[row.accn] = row
    said = [
        (row.end, row.fy - year_position(row.end))
        for row in newest_in_report.values()
        if row.fy is not None
        and row.end in ends
        and abs(row.fy - row.end.year) <= 1
        and row.filed - row.end < OWN_REPORT  # not a later report that only repeats this year
    ]
    labels = {}
    for end in ends:
        offsets = sorted(offset for other, offset in said if same_last_day(end, other))
        if offsets:
            labels[end] = round(year_position(end) + offsets[len(offsets) // 2])
        else:  # by the calendar, where the first days of January belong to the year before
            labels[end] = (end - SAME_PERIOD).year
    return labels


def same_last_day(one: date, other: date) -> bool:
    """Years of 52 or 53 weeks end on a slightly different day each time."""
    apart = abs(year_position(one) - year_position(other)) % 1
    return min(apart, 1 - apart) < 15 / 365


def quarter_label(quarter: Period, years: list[Period], labels: dict[date, int]) -> str:
    """Counted from the end of a financial year, which is its fourth quarter."""
    start, end = quarter
    around = [one for one in years if one[0] - SAME_PERIOD <= start and end <= one[1] + SAME_PERIOD]
    before = [one for one in years if one[1] <= end]
    _, last = (around or before or years[-1:])[0]
    after = round((end - last).days / QUARTER_DAYS) - 1
    return f"Q{after % 4 + 1} {labels[last] + after // 4 + 1}"


# --- Values


def is_rounding(old: Decimal, new: Decimal) -> bool:
    """45,042.7 million in one report and 45,043 million in the next is the same figure."""
    in_millions = new % 1_000_000 == 0 and old % 1_000_000 != 0
    return in_millions and abs(new - old) <= min(Decimal(500_000), abs(old) / 2000)


type Statement = tuple[date, str, Row | None]  # filed, report, its value; None is unclear


class Said:
    """What the reports say about one period: by report, and then by the SEC's name."""

    def __init__(self, rows: Rows, period: Period) -> None:
        self.reports: dict[str, dict[str, Row]] = defaultdict(dict)
        self.unclear: set[tuple[str, str]] = set()  # a report gives a name two values
        for name, some in rows.items():
            for row in some:
                if not is_same(row, period):
                    continue
                other = self.reports[row.accn].get(name)
                if other is None or is_rounding(row.val, other.val):
                    self.reports[row.accn][name] = row
                elif row.val != other.val and not is_rounding(other.val, row.val):
                    self.unclear.add((row.accn, name))


def profits_of(names: tuple[str, ...], periods: list[Said]) -> list[list[Statement]]:
    """For figures other than sales: the first name counts, and another only with proof."""
    usable: tuple[str, ...] = names[:1]
    for name in names[1:]:
        pairs = [
            (values.get(name), values.get(names[0]))
            for one in periods
            for values in one.reports.values()
        ]
        first_is_used = any(first for _, first in pairs)
        agrees = any(row and first and row.val == first.val for row, first in pairs)
        contradicts = any(row and first and row.val != first.val for row, first in pairs)
        if not first_is_used or (agrees and not contradicts):
            usable += (name,)
    found = []
    for one in periods:
        statements: list[Statement] = []
        for accn, values in one.reports.items():
            used = next((name for name in usable if name in values), None)
            if used is None:
                continue
            row = values[used]
            minorities = values.get(MINORITIES)
            if used == "ProfitLoss" and minorities and minorities.val != 0:
                continue
            is_clear = (accn, used) not in one.unclear
            statements.append((row.filed, accn, row if is_clear else None))
        found.append(statements)
    return found


type Pair = tuple[Row, Row]  # the profit before tax, and the other income


def per_share_of(periods: list[Said]) -> list[list[Statement]]:
    """The profit per share as each report gives it. One that does not fit its report's own net
    profit and number of shares is unclear."""
    return [
        [
            (filed, accn, None if row and is_too_large(row, one.reports[accn]) else row)
            for filed, accn, row in statements
        ]
        for one, statements in zip(periods, profits_of(PER_SHARE, periods), strict=True)
    ]


def is_too_large(row: Row, values: dict[str, Row]) -> bool:
    shares, profit = values.get(SHARES), values.get(NET_PROFIT)
    if shares is None or profit is None or profit.val == 0:
        return False
    return abs(row.val * shares.val) > TOO_LARGE * abs(profit.val)


def unnamed_profits(
    stated: list[list[Statement]], sales: list[list[Statement]], periods: list[Said]
) -> tuple[list[list[Statement]], list[dict[str, Pair]]]:
    """The operating profit of a company that names none, and what each report gives it from.

    The profit before tax without the other income is the operating profit only if nothing else
    stands between them, such as interest. So a report counts when its sales without its costs
    give the same amount. A report with other values that does not prove them makes the profit
    unclear.
    """
    found: list[list[Statement]] = []
    proofs: list[dict[str, Pair]] = []
    for named, of_sales, one in zip(stated, sales, periods, strict=True):
        found.append([])
        proofs.append({})
        if named:
            continue
        whole = {accn: row for _, accn, row in of_sales}
        unproven = []
        for accn, values in one.reports.items():
            before_tax, other = parts_in(values)
            row = whole.get(accn)
            is_clear = not any(accn == unclear for unclear, _ in one.unclear)
            costs = costs_of(values)
            if before_tax and other and row and is_clear and len(costs) > 1:
                profit = before_tax.val - other.val
                if row.val - sum(costs) == profit:  # a statement adds up to the last digit
                    proofs[-1][accn] = (before_tax, other)
                    result = before_tax.model_copy(update={"val": profit})
                    found[-1].append((row.filed, accn, result))
                    continue
            unproven.append((accn, before_tax, other))
        for accn, before_tax, other in unproven:
            known = proofs[-1].values()
            for place, given in enumerate((before_tax, other)):
                if given and known and all(differs(given, pair[place]) for pair in known):
                    found[-1].append((given.filed, accn, None))
                    break
    return found, proofs


def parts_in(values: dict[str, Row]) -> tuple[Row | None, Row | None]:
    before_tax = {row.val: row for name, row in values.items() if name.startswith(BEFORE_TAX)}
    only = next(iter(before_tax.values())) if len(before_tax) == 1 else None
    return only, values.get(OTHER_INCOME)


def differs(one: Row, other: Row) -> bool:
    """More than by rounding to millions."""
    is_rounded = one.val % 1_000_000 == 0 or other.val % 1_000_000 == 0
    return abs(one.val - other.val) > (500_000 if is_rounded else 0)


def costs_of(values: dict[str, Row]) -> list[Decimal]:
    lines = [next((values[name] for name in line if name in values), None) for line in COSTS]
    return [row.val for row in lines if row]


def all_sales(values: dict[str, Row]) -> Row | None:
    """The value that the report's own sums show to be all sales, if they show one."""
    sums = [
        values[one].val + values[other].val
        for one, other in SUMS
        if one in values and other in values
    ]
    fitting = [
        values[name]
        for name in NAMES["sales"]
        if name in values
        and any(abs(total - values[name].val) <= allowed(values[name].val) for total in sums)
    ]
    return fitting[0] if len({row.val for row in fitting}) == 1 else None


def allowed(value: Decimal) -> Decimal:
    """What rounding can do to a sum of two."""
    return Decimal(1_000_000 if value % 1_000_000 == 0 else 1_000)


def sales_of(periods: list[Said]) -> list[list[Statement]]:
    """All sales, and never only a part of them.

    A company can report all sales, and sales to customers beside them. The second can be equal,
    smaller, or larger (after losses on hedges). When a report has more than one value and
    nothing decides, its sales are unclear.
    """
    found: list[list[Statement]] = [[] for _ in periods]
    known: list[set[Decimal]] = [set() for _ in periods]  # values that are all sales
    right, wrong = names_by_sums(periods)
    trusted, parts = set(right), set(wrong)  # grows with what each report shows
    alone: list[tuple[int, str, Row]] = []  # only a name that can be a part
    for place, one in enumerate(periods):
        for accn, values in one.reports.items():
            mine = {name: values[name] for name in NAMES["sales"] if name in values}
            if not mine:
                continue
            filed = next(iter(mine.values())).filed
            row = None
            if not any((accn, name) in one.unclear for name in mine):
                if not mine.keys() & set(TOTALS) and all_sales(values) is None:
                    name, first = next(iter(mine.items()))
                    others = [other.val for name, other in mine.items() if name != WITH_TAX]
                    if len(set(others)) <= 1 and not larger(values, first):
                        alone.append((place, name, first))
                        continue
                else:
                    row = whole_of(mine, values, right - wrong, wrong)
            found[place].append((filed, accn, row))
            if row is not None:
                known[place].add(row.val)
                trusted |= {name for name, other in mine.items() if other.val == row.val}
                parts |= {name for name, other in mine.items() if other.val != row.val}

    # A name that can be a part, and stands alone, counts when it once gave a known value.
    if not any(known) and alone:
        trusted.add(alone[0][1])
    while True:
        for place, name, row in alone:
            if name in trusted - parts:
                known[place].add(row.val)
        more = {name for place, name, row in alone if row.val in known[place]} - trusted
        if not more:
            break
        trusted |= more
    for place, name, row in alone:
        if name in trusted - parts:
            found[place].append((row.filed, row.accn, row))
    return found


def names_by_sums(periods: list[Said]) -> tuple[set[str], set[str]]:
    """The names that some report's own sums show to be all sales, and those they show not to be."""
    right: set[str] = set()
    wrong: set[str] = set()
    for one in periods:
        for values in one.reports.values():
            if row := all_sales(values):
                for name in values.keys() & set(NAMES["sales"]):
                    (right if values[name].val == row.val else wrong).add(name)
    return right, wrong


def whole_of(
    mine: dict[str, Row], values: dict[str, Row], reputable: set[str], wrong: set[str]
) -> Row | None:
    """All sales in one report: by its own sums, else when nothing in it speaks against the
    total, else by the one name that is right in other reports."""
    if row := all_sales(values):
        return row
    totals = [mine[name] for name in TOTALS if name in mine and name not in wrong]
    parts = [mine[name] for name in mine if name not in (*TOTALS, WITH_TAX)]
    if len({row.val for row in totals}) == 1 and all(row.val <= totals[0].val for row in parts):
        return totals[0]
    fitting = [row for name, row in mine.items() if name in reputable]
    return fitting[0] if len({row.val for row in fitting}) == 1 else None


def larger(values: dict[str, Row], row: Row) -> bool:
    return any(
        "Revenue" in name and not NOT_A_TOTAL.search(name) and other.val > row.val
        for name, other in values.items()
    )


class Version(NamedTuple):
    first: Row  # the first report with this value
    until: date  # when the last one with it was filed
    current: bool


def versions_of(statements: list[Statement]) -> list[Version]:
    """The values a figure had, oldest first. The last one is the figure, unless the newest
    report about it is unclear: then the figure is missing."""
    versions: list[Version] = []
    clear = False
    for filed, _, row in sorted(statements, key=lambda one: one[:2]):
        clear = row is not None
        if row is None:
            continue
        last = versions[-1].first.val if versions else None
        if last is not None and (last == row.val or is_rounding(last, row.val)):
            versions[-1] = versions[-1]._replace(until=filed)
        else:
            versions.append(Version(row, filed, False))
    if clear:
        versions[-1] = versions[-1]._replace(current=True)
    return versions


def currency_of(concepts: dict[str, Concept], newest: str) -> str | None:
    """The currency of the newest annual report. Some add a translation of a few figures."""
    used = Counter(
        unit
        for concept in concepts.values()
        for unit, rows in concept.units.items()
        for row in rows
        if row.accn == newest and re.fullmatch(r"[A-Z]{3}", unit)
    )
    ranked = used.most_common(2)
    if not ranked or (len(ranked) == 2 and ranked[0][1] == ranked[1][1]):
        return None
    return ranked[0][0]


# --- All of it


def reading_of(
    sec_id: int, facts_text: bytes | None, submissions_text: bytes, years: int, quarters: int
) -> Reading:
    """`facts_text` is None when the SEC has no figures for the company."""
    submissions = parsed(Submissions, submissions_text, "submissions")
    if submissions.cik != sec_id:
        raise SourceError("odd", "submissions: about another company")
    reports = reports_of(sec_id, submissions)
    latest = tuple(reports.values())

    def reading(coverage: Coverage, figures: tuple[Figure, ...] = ()) -> Reading:
        return Reading(submissions.name, coverage, latest, figures)

    if facts_text is None:
        return reading("none")
    facts = parsed(Facts, facts_text, "companyfacts")
    if facts.cik != sec_id:
        raise SourceError("odd", "companyfacts: about another company")

    shown = {name for names in NAMES.values() for name in names}
    helping = {
        *(MINORITIES, OTHER_INCOME),
        *(name for names in SUMS for name in names),
        *(name for line in COSTS for name in line),
    }
    given = facts.facts.get("us-gaap", {})
    concepts = {
        name: checked(name, content)
        for name, content in given.items()
        if name in shown | helping or ("Revenue" in name and not NOT_A_TOTAL.search(name))
    }
    annual = [
        row
        for concept in concepts.values()
        for rows in concept.units.values()
        for row in rows
        if row.form in ANNUAL_FORMS
    ]
    newest = max(annual, key=lambda row: (row.filed, row.accn), default=None)
    other = newest_annual_filing(facts.facts.get("ifrs-full", {}))
    if other and (newest is None or other > newest.filed):
        return reading("unsupported")
    if newest is None or (currency := currency_of(concepts, newest.accn)) is None:
        return reading("none")

    rows: Rows = defaultdict(list)
    for name, concept in concepts.items():
        rows[name] = [row for row in concept.units.get(currency, []) if row.form in FORMS]
    # Counted in other units, and kept apart: they never decide which years there are.
    of_shares = {
        name: [
            row
            for row in checked(name, given[name]).units.get(unit, [])
            if row.form in FORMS and in_span(row, "year")
        ]
        for name, unit in (*((one, f"{currency}/shares") for one in PER_SHARE), (SHARES, "shares"))
        if name in given
    }
    every = [row for name, some in rows.items() if name in shown for row in some]
    year_periods = periods_of(every, "year", years)
    if not year_periods:
        return reading("none")
    labels = labels_of(year_periods, every)

    figures: list[Figure] = []
    own_quarters = without_side_quarters([row for row in every if in_span(row, "quarter")])
    quarter_periods = periods_of(own_quarters, "quarter", quarters)
    cash = [row for name in NAMES["operating_cash_flow"] for row in rows[name]]
    spans: tuple[tuple[Span, list[Period]], ...] = (
        ("year", year_periods),
        ("quarter", quarter_periods),
        ("to_date", to_date_of(cash, quarter_periods, year_periods)),
    )
    for span, periods in spans:
        fitting: Rows = defaultdict(list)
        for name, some in rows.items():
            fitting[name] = [
                row
                for row in some
                if in_span(row, span)
                # A report can also give the last six months, which begin elsewhere.
                and (span != "to_date" or any(fits(row, period) for period in periods))
            ]
        said = [Said(fitting, period) for period in periods]
        stated: dict[Measure, list[list[Statement]]] = {}
        for measure, names in NAMES.items():
            if span != "to_date":
                stated[measure] = sales_of(said) if measure == "sales" else profits_of(names, said)
            elif measure == "operating_cash_flow":  # the rest have quarters of their own
                stated[measure] = profits_of(names, said)
        if span == "year":
            with_net_profit = {**of_shares, NET_PROFIT: fitting[NET_PROFIT]}
            stated["profit_per_share"] = per_share_of(
                [Said(with_net_profit, period) for period in periods]
            )
        proofs: list[dict[str, Pair]] = [{} for _ in periods]
        if span != "to_date":
            profits, proofs = unnamed_profits(stated["operating_profit"], stated["sales"], said)
            # Where a report names one, the others are empty.
            named = stated["operating_profit"]
            stated["operating_profit"] = [a or b for a, b in zip(named, profits, strict=True)]
        for measure, statements in stated.items():
            for (start, end), of_period, pairs in zip(periods, statements, proofs, strict=True):
                label = (
                    str(labels[end])
                    if span == "year"
                    else quarter_label((start, end), year_periods, labels)
                )
                for first, until, is_current in versions_of(of_period):
                    report = reports.get(first.accn) or Report(
                        first.accn, first.form, first.filed, None, report_url(sec_id, first.accn)
                    )
                    parts: list[tuple[Measure, Row]] = [(measure, first)]
                    if measure == "operating_profit" and first.accn in pairs:
                        # Kept are the two that the report gives. The page calculates again.
                        before_tax, other_income = pairs[first.accn]
                        parts = [("profit_before_tax", before_tax), ("other_income", other_income)]
                    figures += [
                        Figure(
                            *(name, span, label, start, end),
                            *(row.val, currency, report, is_current, until),
                        )
                        for name, row in parts
                    ]
    return reading("figures", tuple(figures))


def checked(name: str, content: Any) -> Concept:
    try:
        return Concept.model_validate(content)
    except ValidationError as error:
        where = ".".join(map(str, error.errors()[0]["loc"]))
        raise SourceError("odd", f"companyfacts: {name}: unexpected {where}") from None


def newest_annual_filing(taxonomy: dict[str, Any]) -> date | None:
    """When the last annual report with any figure in this taxonomy was filed."""
    return max(
        (
            row.filed
            for name, content in taxonomy.items()
            for rows in checked(name, content).units.values()
            for row in rows
            if row.form in ANNUAL_FORMS
        ),
        default=None,
    )
