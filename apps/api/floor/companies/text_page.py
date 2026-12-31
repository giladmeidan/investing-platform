"""What the reading page shows of a report, from what is stored."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from urllib.parse import quote

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from floor.companies.models import (
    Company,
    Report,
    ReportPart,
    ReportPassage,
    ReportText,
    ReportTextTry,
)
from floor.companies.page import ReportLink
from floor.companies.text_reading import Which, newest_reports
from floor.sources.company_reports import PartName, PartState, PassageKind, Problem
from floor.sources.report_parts import PARTS, family_of


class LastTry(BaseModel):
    tried_at: datetime
    problem: Problem | None


class TextState(BaseModel):
    """One of the two reports that can be read here."""

    which: Which
    newest: ReportLink
    readable: bool  # False: the app has no rules for this form
    shown: ReportLink | None  # the newest one whose text is stored; can be an older one
    read_at: datetime | None
    last_try: LastTry | None  # of the newest one


class ShownPart(BaseModel):
    name: PartName
    state: PartState
    heading: str
    url: str  # opens the original at this part
    passages: int


class ShownPassage(BaseModel):
    number: int
    kind: PassageKind
    text: str
    url: str  # opens the original at or just before this passage


class TextPage(BaseModel):
    ticker: str
    name: str
    text: TextState | None  # empty: no such report is known
    parts: list[ShownPart]
    part: PartName | None  # the one whose passages these are
    passages: list[ShownPassage]


def states_of(session: Session, company: Company) -> list[TextState]:
    return [
        state_of(session, company, which, report)[0]
        for which, report in newest_reports(session, company).items()
    ]


def state_of(
    session: Session, company: Company, which: Which, newest: Report
) -> tuple[TextState, ReportText | None]:
    # Between two rules' editions of the same report, the newer rules.
    texts = session.scalars(
        select(ReportText)
        .join(ReportText.report)
        .where(Report.company_id == company.id, Report.sec_id == company.sec_id)
        .order_by(Report.filed_on.desc(), Report.number.desc(), ReportText.rules.desc())
    )
    is_quarterly = which == "quarterly"
    held = next(
        (one for one in texts if is_quarterly == (family_of(one.report.form) == "10-Q")), None
    )
    tried = session.get(ReportTextTry, newest.id)
    state = TextState(
        which=which,
        newest=ReportLink.model_validate(newest),
        readable=family_of(newest.form) is not None,
        shown=ReportLink.model_validate(held.report) if held else None,
        read_at=held.read_at if held else None,
        last_try=LastTry.model_validate(tried, from_attributes=True) if tried else None,
    )
    return state, held


def text_page_of(
    session: Session, company: Company, which: Which, wanted: PartName | None
) -> TextPage:
    """Without a part: the first one that has text."""
    page = TextPage(
        ticker=company.ticker, name=company.name, text=None, parts=[], part=None, passages=[]
    )
    newest = newest_reports(session, company).get(which)
    if newest is None:
        return page
    page.text, held = state_of(session, company, which, newest)
    if held is None:
        return page
    counts = {
        part_id: count
        for part_id, count in session.execute(
            select(ReportPassage.part_id, func.count())
            .where(ReportPassage.text_id == held.id)
            .group_by(ReportPassage.part_id)
        )
    }
    rows = {
        row.name: row
        for row in session.scalars(select(ReportPart).where(ReportPart.text_id == held.id))
    }
    url = held.report.url
    names = [name for name in PARTS[family_of(held.report.form) or ""][1] if name in rows]
    page.parts = [
        ShownPart(
            name=name,
            state=rows[name].state,  # type: ignore[arg-type]  # checked by the database
            heading=rows[name].heading,
            url=place_in(url, rows[name].anchor, short(rows[name].heading)),
            passages=counts.get(rows[name].id, 0),
        )
        for name in names
    ]
    with_text = [name for name in names if rows[name].state == "found"]
    page.part = wanted if wanted in names else (with_text or names)[0]
    finder = finder_of(session, held.id)
    page.passages = [
        ShownPassage(
            number=row.number,
            kind=row.kind,  # type: ignore[arg-type]
            text=row.text,
            url=place_in(
                url, row.anchor, "" if row.kind == "table" else finder.words(row.number, row.text)
            ),
        )
        for row in session.scalars(
            select(ReportPassage)
            .where(ReportPassage.part_id == rows[page.part].id)
            .order_by(ReportPassage.number)
        )
    ]
    return page


WORDS = 8


def short(text: str) -> str:
    return " ".join(text.split()[:WORDS])


class Finder:
    """How many of a passage's first words a browser needs to find it, and not an earlier one that
    starts the same way."""

    def __init__(self, passages: Iterable[tuple[int, str]]) -> None:
        self._starts: dict[int, int] = {}
        texts, at = [], 0
        for number, text in passages:
            plain = " ".join(text.split()).lower()
            self._starts[number] = at
            texts.append(plain)
            at += len(plain) + 1
        self._all = "\n".join(texts)

    def words(self, number: int, text: str) -> str:
        words = text.split()
        for count in range(WORDS, len(words)):
            first = " ".join(words[:count])
            if self._all.find(first.lower(), 0, self._starts[number]) < 0:
                return first
        return " ".join(words)


def finder_of(session: Session, text_id: int) -> Finder:
    rows = session.execute(
        select(ReportPassage.number, ReportPassage.text)
        .where(ReportPassage.text_id == text_id)
        .order_by(ReportPassage.number)
    )
    return Finder((number, text) for number, text in rows)


def place_in(url: str, anchor: str, text: str) -> str:
    """The original, at the nearest place its page has a name for. Browsers that can also look
    for these words; the others ignore that and stay at the place."""
    words = " ".join(text.split())
    find = f":~:text={quote(words, safe='').replace('-', '%2D')}" if words else ""
    return f"{url}#{anchor}{find}" if anchor or find else url
