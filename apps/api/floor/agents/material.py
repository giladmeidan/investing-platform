"""What a run works with, from what is stored: the passages in pieces, and the figures.

A stored passage never changes, nor does a stored figure. So a run that goes on after a stop finds
exactly what it began with.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from floor.agents.checks import TO_A_MACHINE
from floor.agents.numbers import Place
from floor.agents.shapes import Figure
from floor.companies.models import Company, ReportPart, ReportPassage, ReportText
from floor.companies.page import CompanyPage, Period, Value, comparable, page_of
from floor.companies.text_page import state_of
from floor.companies.text_reading import Which, newest_reports
from floor.core.settings import Settings
from floor.sources.company_reports import PartName

LETTERS: dict[Which, str] = {"annual": "A", "quarterly": "Q"}
MEASURES = {
    "sales": "sales",
    "operating_profit": "operating profit",
    "net_profit": "net profit",
    "operating_cash_flow": "operating cash flow",
}
# Figures that ours can be calculated from. No model gets them, but the owner can open them.
PARTS = {"profit_before_tax": "profit before tax", "other_income": "other income and expenses"}
LEADS_TO = 3  # so many passages above a table can say what it is in
YEARS = 3  # of figures of ours that the writer gets


class TextUsed(BaseModel):
    letter: str  # "A" or "Q", which its passages' names begin with
    which: Which
    text_id: int
    form: str
    period_end: date | None
    found: list[PartName]
    missing: list[PartName]


class Piece(BaseModel):
    """What one question to the reader holds."""

    letter: str
    part: PartName
    numbers: list[int]


class Plan(BaseModel):
    company: str
    texts: list[TextUsed]
    pieces: list[Piece]
    figures: dict[str, Figure]
    withheld: int  # passages that talk to a machine, so no model gets them


@dataclass(frozen=True)
class Given:
    """A passage by the name the models know it by, such as "A12"."""

    text_id: int
    number: int
    kind: str
    place: Place


def texts_of(session: Session, company: Company) -> list[ReportText]:
    """The newest stored annual report, and the quarterly one if it is later."""
    newest = newest_reports(session, company)
    held = {
        which: text
        for which, report in newest.items()
        if (text := state_of(session, company, which, report)[1])
    }
    annual, quarterly = held.get("annual"), held.get("quarterly")
    if annual and quarterly and quarterly.report.filed_on <= annual.report.filed_on:
        quarterly = None
    return [text for text in (annual, quarterly) if text]


def used(session: Session, text: ReportText) -> TextUsed:
    is_quarterly = text.report.form.startswith("10-Q")
    which: Which = "quarterly" if is_quarterly else "annual"
    parts = session.scalars(
        select(ReportPart).where(ReportPart.text_id == text.id).order_by(ReportPart.id)
    ).all()
    return TextUsed(
        letter=LETTERS[which],
        which=which,
        text_id=text.id,
        form=text.report.form,
        period_end=text.report.period_end,
        found=[part.name for part in parts if part.state == "found"],  # type: ignore[misc]
        missing=[part.name for part in parts if part.state != "found"],  # type: ignore[misc]
    )


def passages_of(session: Session, texts: list[TextUsed]) -> dict[str, Given]:
    """Every passage of the parts that were found."""
    given = {}
    for text in texts:
        rows = session.execute(
            select(ReportPassage, ReportPart.name)
            .join(ReportPart, ReportPart.id == ReportPassage.part_id)
            .where(ReportPassage.text_id == text.text_id, ReportPart.state == "found")
            .order_by(ReportPassage.number)
        ).all()
        above: list[str] = []
        part = None
        for row, name in rows:
            above = above if name == part else []
            part = name
            is_table = row.kind == "table"
            before = "\n".join(above[-LEADS_TO:]) if is_table else ""
            given[f"{text.letter}{row.number}"] = Given(
                *(text.text_id, row.number, row.kind, Place(row.text, is_table, before))
            )
            # What is withheld from the models is withheld as the words above a table too.
            if not is_table and not TO_A_MACHINE.search(row.text):
                above.append(row.text)
    return given


def plan_of(session: Session, company: Company, settings: Settings) -> Plan:
    texts = [used(session, text) for text in texts_of(session, company)]
    given = passages_of(session, texts)
    shown = {name: one for name, one in given.items() if not TO_A_MACHINE.search(one.place.text)}
    pieces = []
    for text in texts:
        for part in text.found:
            numbers = session.scalars(
                select(ReportPassage.number)
                .join(ReportPart, ReportPart.id == ReportPassage.part_id)
                .where(ReportPassage.text_id == text.text_id, ReportPart.name == part)
                .order_by(ReportPassage.number)
            )
            mine = [shown[name] for one in numbers if (name := f"{text.letter}{one}") in shown]
            pieces += [
                Piece(letter=text.letter, part=part, numbers=numbers)
                for numbers in cut(mine, settings.file_piece_characters)
            ]
    return Plan(
        company=company.name,
        texts=texts,
        pieces=pieces,
        figures=figures_of(page_of(session, company, settings)),
        withheld=len(given) - len(shown),
    )


def cut(passages: list[Given], most: int) -> list[list[int]]:
    """Pieces of at most so many characters, unless one passage alone has more.

    A piece that begins in the middle also gets the heading it stands under.
    """
    pieces: list[list[int]] = []
    size, heading = 0, None
    for one in passages:
        length = len(one.place.text)
        if not pieces or size + length > most:
            pieces.append([heading] if pieces and heading and one.kind != "heading" else [])
            size = 0
        pieces[-1].append(one.number)
        size += length
        if one.kind == "heading":
            heading = one.number
    return [piece for piece in pieces if piece]


# --- Our own figures


def figures_of(page: CompanyPage, years: int = YEARS) -> dict[str, Figure]:
    """What a sentence can point at: the last years, and the newest quarter if it is later."""
    found: list[Figure] = []
    for period in page.years[:years]:
        found += figures_in(period, page.years)
        before = year_before(period, page.years)
        if before and not can_compare(period, before):
            break  # the writer would compare them
    newest = page.quarters[0] if page.quarters else None
    if newest and newest.end and (not page.years or newest.end > (page.years[0].end or date.min)):
        found += figures_in(newest, page.quarters)
        before = year_before(newest, page.quarters)
        if before and can_compare(newest, before):
            found += figures_in(before, [])
    return {f"F{at}": one for at, one in enumerate(found, start=1)}


def year_before(period: Period, periods: list[Period]) -> Period | None:
    label = f"{period.label[:-4]}{int(period.label[-4:]) - 1}"
    return next((one for one in periods if one.label == label), None)


def can_compare(period: Period, before: Period) -> bool:
    """Whether every measure was counted in the same way in both, as on the company's page."""
    both = [(getattr(period, one), getattr(before, one)) for one in MEASURES]
    return all(comparable(now, then) for now, then in both if now and then)


def name_of(period: Period) -> str:
    """ "FY 2025" or "Q1 FY 2026"."""
    quarter = f"{period.label[:2]} " if period.label.startswith("Q") else ""
    return f"{quarter}FY {period.label[-4:]}"


def figures_in(period: Period, all_periods: list[Period]) -> list[Figure]:
    if period.end is None:
        return []
    name = name_of(period)
    end = period.end.isoformat()
    found = []
    for measure in MEASURES:
        value: Value | None = getattr(period, measure)
        if value:
            shown = f"{amount(value.value, value.currency)} ({name})"
            found.append(
                Figure(
                    measure=measure,
                    shown=shown,
                    value=str(value.value),
                    end=end,
                    figures=value.ids,
                )
            )
    before = year_before(period, all_periods)
    if period.sales_growth.value is not None and period.sales and before and before.sales:
        found.append(
            Figure(
                measure="sales_growth",
                shown=f"{percent(period.sales_growth.value, signed=True)} "
                f"({name} against {name_of(before)})",
                value=str(period.sales_growth.value),
                end=end,
                figures=period.sales.ids + before.sales.ids,
            )
        )
    if period.operating_margin.value is not None and period.sales and period.operating_profit:
        found.append(
            Figure(
                measure="operating_margin",
                shown=f"{percent(period.operating_margin.value)} ({name})",
                value=str(period.operating_margin.value),
                end=end,
                figures=period.operating_profit.ids + period.sales.ids,
            )
        )
    return found


def amount(value: Decimal, currency: str) -> str:
    """In millions, as on the company's page: small amounts with one digit after the point."""
    millions = value / 1_000_000
    digits = 0 if abs(millions) >= 10_000 else 1
    if value and abs(millions) < Decimal("0.1"):
        return f"{currency} {minus(f'{value:,f}')}"
    return f"{currency} {minus(f'{millions:,.{digits}f}')} million"


def percent(value: float, signed: bool = False) -> str:
    text = f"{value * 100:.1f}"
    text = "0.0" if text == "-0.0" else text
    return f"{'+' if signed and value > 0 and text != '0.0' else ''}{minus(text)}%"


def minus(text: str) -> str:
    return text.replace("-", "\u2212")
