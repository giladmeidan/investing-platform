"""What the floor needs to know from a company's reports, whoever publishes them."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal, Protocol

Measure = Literal[
    "sales",
    "operating_profit",
    "net_profit",
    "operating_cash_flow",
    # Only where a report names no operating profit, and its own costs prove that the first
    # without the second is one: see `unnamed_profits` in sec_answers.py.
    "profit_before_tax",
    "other_income",
    # Diluted, of one share, as the report counts its shares. For years only.
    "profit_per_share",
]
# to_date: from the start of the financial year to the end of its second or third quarter.
Span = Literal["year", "quarter", "to_date"]
# figures: there are some. unsupported: the reports use an accounting taxonomy we cannot read yet.
# none: the source has no figures for this company.
Coverage = Literal["figures", "unsupported", "none"]
# no_contact: SEC_CONTACT is not set. unreachable: slow or away. refused: it said no.
# unknown_company: it has no company with this number. odd: an answer we cannot trust.
# The parts of a report's text that the floor reads.
PartName = Literal["business", "risks", "management"]
# elsewhere: the report has the part, but it only says where its text is.
PartState = Literal["found", "elsewhere", "not_found"]
PassageKind = Literal["heading", "text", "table"]
Problem = Literal["no_contact", "unreachable", "refused", "unknown_company", "odd"]


@dataclass(frozen=True)
class Report:
    number: str  # the source's own number for it
    form: str
    filed_on: date
    period_end: date | None
    url: str


@dataclass(frozen=True)
class Figure:
    """One value as one report stated it."""

    measure: Measure
    span: Span
    label: str  # "2025", or "Q3 2025", in the company's own financial years
    start: date
    end: date
    value: Decimal
    currency: str
    report: Report
    current: bool  # False: a later report gave another value
    stated_until: date  # when the last report that gives this same value was filed


@dataclass(frozen=True)
class Reading:
    company: str  # the name the source has for this company
    coverage: Coverage
    reports: tuple[Report, ...]  # the latest annual and quarterly ones, newest first
    figures: tuple[Figure, ...]


@dataclass(frozen=True)
class Passage:
    """A heading, a paragraph or a table. Its number never changes once it is stored."""

    number: int  # within the report, from 1
    kind: PassageKind
    text: str  # a table has a line for each row, and " | " between its cells
    anchor: str  # the nearest named place in the report's page, or empty


@dataclass(frozen=True)
class Part:
    name: PartName
    state: PartState
    heading: str  # as the report has it
    anchor: str
    passages: tuple[Passage, ...]  # none when it was not found


@dataclass(frozen=True)
class Security:
    """Something of the company on an exchange, as the first page of a report names it."""

    symbol: str
    title: str


@dataclass(frozen=True)
class Cover:
    securities: tuple[Security, ...] = ()
    shares: Decimal | None = None  # of all kinds together; empty: not marked
    depositary: bool = False  # its text speaks of shares that stand for the company's own


@dataclass(frozen=True)
class ReportText:
    rules: int  # the edition of our reading rules
    characters: int  # of the whole report, as a reader sees it
    parts: tuple[Part, ...]
    cover: Cover = Cover()


class SourceError(Exception):
    """Nothing usable was read. `detail` is for the log and never holds the contact address."""

    def __init__(self, problem: Problem, detail: str) -> None:
        super().__init__(f"{problem}: {detail}")
        self.problem = problem


class CompanyReports(Protocol):
    source: str

    def read(self, sec_id: int) -> Reading:
        """Everything at once, or SourceError. Never a part."""
        ...

    def text(self, form: str, url: str) -> ReportText:
        """The main parts of one report, or SourceError."""
        ...
