"""What each report said about its own period, on the day it was filed. Later reports restate old
periods, after a part was sold for example, and that says nothing about how the period went.

The app stores the day on which a value was first stated and the last one, so it can say what stood
there on any day. A look that comes years late finds the same as one on that day.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from floor.agents.ideas.shapes import Measure, Span
from floor.agents.ideas.wrong_if import PARTS
from floor.companies.models import Figure
from floor.companies.page import Period, ReportLink, Row, Value, periods_of, with_profits
from floor.sources.sec_answers import OWN_REPORT


@dataclass(frozen=True)
class SaidFirst:
    label: str
    value: Decimal
    currency: str | None  # empty: a part, such as 0.12
    report: ReportLink


def said_first(figures: Sequence[Figure], measure: Measure, span: Span) -> list[SaidFirst]:
    """By the day of filing, for each period whose own report gave the measure.

    Growth and margin need more than one figure. All of them count as that report left them. When
    it did not give what is needed, nothing is said about that period, whatever comes later.
    """
    # Of the last good reading: what an older one made of the same reports may have been wrong.
    last = max((one.read_at for one in figures), default=None)
    mine = [one for one in figures if one.span == span and one.read_at == last]
    found: list[SaidFirst] = []
    decided: set[str] = set()
    for day in sorted({one.report.filed_on for one in mine}):
        for period in periods_of(rows_on(mine, day)):
            if period.label in decided or period.end is None or day - period.end >= OWN_REPORT:
                continue
            own = needed(period, measure)
            if own is None:
                continue
            decided.add(period.label)
            report = max((one.report for one in own), key=lambda one: one.filed_on)
            if measure not in PARTS:
                found.append(SaidFirst(period.label, own[0].value, own[0].currency, report))
            elif (part := getattr(period, measure).value) is not None:
                found.append(SaidFirst(period.label, Decimal(str(part)), None, report))
    return found


def needed(period: Period, measure: Measure) -> list[Value] | None:
    """The figures of the period itself. None as long as one is missing."""
    names = {
        "sales_growth": ("sales",),
        "operating_margin": ("sales", "operating_profit"),
    }.get(measure, (measure,))
    held = [value for name in names if (value := getattr(period, name))]
    return held if len(held) == len(names) else None


def rows_on(figures: Sequence[Figure], day: date) -> list[Row]:
    """What the reports up to a day said, by period, newest first."""
    newest: dict[tuple[date, str], Figure] = {}
    for one in sorted(figures, key=lambda one: (one.report.filed_on, one.report.number)):
        if one.report.filed_on <= day:
            newest[one.period_end, one.measure] = one
    rows: dict[date, Row] = {}
    for one in newest.values():
        row = rows.setdefault(one.period_end, (one.period_start, one.period_end, one.label, {}))
        row[3][one.measure] = Value(
            ids=[one.id],
            value=one.value,
            currency=one.currency,
            read_at=one.read_at,
            report=ReportLink.model_validate(one.report),
            stated_until=min(one.stated_until, day),
            corrected=False,  # nobody asks here
        )
    return with_profits([rows[end] for end in sorted(rows, reverse=True)])
