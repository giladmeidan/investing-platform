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

# The names a figure can have, the most complete one first. A name further down counts only for a
# company whose reports never gave it another value than the name above it: it may be only a part.
NAMES: dict[Measure, tuple[str, ...]] = {
    "sales": (
        "Revenues",
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
        "SalesRevenueNet",
    ),
    "operating_profit": ("OperatingIncomeLoss",),
    # The shareholders' part first. ProfitLoss also holds the part of minority owners.
    "net_profit": ("NetIncomeLoss", "ProfitLoss"),
    "operating_cash_flow": ("NetCashProvidedByUsedInOperatingActivities",),
}

# Not shown, but they prove that the value beside them in the same report is not the whole.
MINORITIES = "NetIncomeLossAttributableToNoncontrollingInterest"
LARGER: dict[str, tuple[str, ...]] = {
    "Revenues": NAMES["sales"][1:3],  # all sales cannot be less than the sales to customers
    "RevenueFromContractWithCustomerExcludingAssessedTax": ("RevenuesNetOfInterestExpense",),
    "RevenueFromContractWithCustomerIncludingAssessedTax": ("RevenuesNetOfInterestExpense",),
}

# In days. Some companies use years of 52 or 53 weeks, and quarters of 12 to 16 weeks.
LENGTH: dict[Span, tuple[int, int]] = {"year": (350, 380), "quarter": (80, 120)}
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


class Said:
    """What the reports say about one period, by the SEC's name and then by report."""

    def __init__(self, rows: Rows, period: Period) -> None:
        self.values: dict[str, dict[str, Row]] = defaultdict(dict)
        self.unclear: set[str] = set()  # reports that contradict themselves
        for name, some in rows.items():
            for row in some:
                if not is_same(row, period):
                    continue
                other = self.values[name].get(row.accn)
                if other is None or is_rounding(row.val, other.val):
                    self.values[name][row.accn] = row
                elif row.val != other.val and not is_rounding(other.val, row.val):
                    self.unclear.add(row.accn)
        self.leave_out_parts()

    def leave_out_parts(self) -> None:
        """Values that the same report shows to be only a part, or more than the whole."""
        for name, larger in LARGER.items():
            for accn, row in list(self.values[name].items()):
                if any(
                    accn in self.values[other] and self.values[other][accn].val > row.val
                    for other in larger
                ):
                    del self.values[name][accn]
        for accn, row in self.values[MINORITIES].items():
            if row.val != 0:
                self.values["ProfitLoss"].pop(accn, None)


def usable_names(names: tuple[str, ...], periods: list[Said]) -> list[str]:
    """The names that mean the whole for this company.

    Next to better names, a name must have given the same value as one of them for some period,
    and never another value in the same report. Without that proof it may be only a part.
    """
    usable: list[str] = []
    for name in names:
        beside = [
            (one.values[name], one.values[better])
            for better in usable
            for one in periods
            if one.values[better]
        ]
        agrees = any(
            {row.val for row in mine.values()} & {row.val for row in others.values()}
            for mine, others in beside
        )
        contradicts = any(
            mine[accn].val != others[accn].val
            for mine, others in beside
            for accn in mine.keys() & others.keys()
        )
        if not beside or (agrees and not contradicts):
            usable.append(name)
    return usable


class Version(NamedTuple):
    first: Row  # the first report with this value
    until: date  # when the last one with it was filed
    current: bool


def values_of(rows: Rows, names: tuple[str, ...], periods: list[Period]) -> list[list[Version]]:
    """For each period the values it had, oldest first. The last one is the figure, unless the
    newest report about it contradicts itself: then the figure is missing."""
    said = [Said(rows, period) for period in periods]
    usable = usable_names(names, said)
    found = []
    for one in said:
        by_report: dict[str, Row] = {}
        for name in reversed(usable):
            by_report |= one.values[name]
        versions: list[Version] = []
        clear = True
        for row in sorted(by_report.values(), key=lambda row: (row.filed, row.accn)):
            clear = row.accn not in one.unclear
            if not clear:
                continue
            last = versions[-1].first.val if versions else None
            if last is not None and (last == row.val or is_rounding(last, row.val)):
                versions[-1] = versions[-1]._replace(until=row.filed)
            else:
                versions.append(Version(row, row.filed, False))
        if versions and clear:
            versions[-1] = versions[-1]._replace(current=True)
        found.append(versions)
    return found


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

    wanted = {name for names in [*NAMES.values(), *LARGER.values()] for name in names}
    wanted.add(MINORITIES)
    concepts = {
        name: checked(name, content)
        for name, content in facts.facts.get("us-gaap", {}).items()
        if name in wanted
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
    shown = {name for names in NAMES.values() for name in names}
    every = [row for name, some in rows.items() if name in shown for row in some]
    year_periods = periods_of(every, "year", years)
    if not year_periods:
        return reading("none")
    labels = labels_of(year_periods, every)

    figures = []
    own_quarters = without_side_quarters([row for row in every if in_span(row, "quarter")])
    spans: tuple[tuple[Span, list[Period]], ...] = (
        ("year", year_periods),
        ("quarter", periods_of(own_quarters, "quarter", quarters)),
    )
    for span, periods in spans:
        fitting: Rows = defaultdict(list)
        for name, some in rows.items():
            fitting[name] = [row for row in some if in_span(row, span)]
        for measure, names in NAMES.items():
            for (start, end), versions in zip(
                periods, values_of(fitting, names, periods), strict=True
            ):
                label = (
                    str(labels[end])
                    if span == "year"
                    else quarter_label((start, end), year_periods, labels)
                )
                for row, until, is_current in versions:
                    report = reports.get(row.accn) or Report(
                        row.accn, row.form, row.filed, None, report_url(sec_id, row.accn)
                    )
                    figures.append(
                        Figure(
                            *(measure, span, label, start, end),
                            *(row.val, currency, report, is_current, until),
                        )
                    )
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
