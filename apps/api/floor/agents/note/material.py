"""What the editor gets: the text of new announcements, and our figures of a new report.

It never gets the market lines, so that no sentence can join a price to a piece of news.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from floor.agents.ask.search import names_a_time
from floor.agents.checks import TO_A_MACHINE
from floor.agents.material import LEADS_TO, figures_of
from floor.agents.note.models import DailyNote
from floor.agents.note.periods import is_introduction, is_label, names_any_time
from floor.agents.numbers import Place
from floor.agents.shapes import Figure
from floor.companies.models import (
    Announcement,
    AnnouncementDocument,
    AnnouncementPassage,
    Company,
    Report,
)
from floor.companies.models import Figure as Stored
from floor.companies.page import page_of
from floor.core.settings import Settings

A_YEAR = range(350, 381)  # days between the ends of a period and of the one a year before


@dataclass(frozen=True)
class Found:
    """A passage by the name the models know it by, such as "P3"."""

    company: str  # ticker
    announcement_id: int
    number: int
    origin: str  # what it stands in, for the models
    kind: str
    place: Place
    # The nearest heading and the nearest line that leads to others ("In the full year:"), each
    # with its number. They can say that what follows is of another time.
    over: tuple[tuple[int, str], ...] = ()


@dataclass
class Material:
    names: dict[str, str]  # the companies by ticker: all on the list, to know them in a sentence
    passages: dict[str, Found] = field(default_factory=dict)
    figures: dict[str, Figure] = field(default_factory=dict)
    figure_of: dict[str, str] = field(default_factory=dict)  # whose it is
    withheld: int = 0
    cut: bool = False

    @property
    def is_empty(self) -> bool:
        return not self.passages and not self.figures


def material_for(
    session: Session, note: DailyNote, companies: list[Company], settings: Settings
) -> Material:
    material = Material(
        {one.ticker: one.name for one in [*companies, *(event.company for event in note.events)]}
    )
    with_text = [
        (event.company, event.announcement)
        for event in note.events
        if event.announcement and event.announcement.text_read_at
    ]
    # Each gets an equal share, so that a long one takes no room from the others.
    share = min(settings.note_each_characters, settings.note_characters // max(len(with_text), 1))
    for company, announcement in with_text:
        add_text(session, material, company, announcement, share)
    for event in note.events:
        if event.report:
            add_figures(session, material, event.company, event.report, settings)
    return material


def add_text(
    session: Session, material: Material, company: Company, announcement: Announcement, share: int
) -> None:
    """Every page from its beginning, where the news stands. What one leaves is for the next."""
    pages = [one for one in announcement.documents if one.why_not is None]
    for left, page in zip(range(len(pages), 0, -1), pages, strict=True):
        room = share // left
        used = add_page(session, material, company, announcement, page, room)
        share -= used


def add_page(
    session: Session,
    material: Material,
    company: Company,
    announcement: Announcement,
    page: AnnouncementDocument,
    room: int,
) -> int:
    rows = session.scalars(
        select(AnnouncementPassage)
        .where(AnnouncementPassage.document_id == page.id)
        .order_by(AnnouncementPassage.number)
    )
    origin = f"{page.kind} of a form {announcement.form} filed {announcement.filed_on:%d %B %Y}"
    used, above, heading, over = 0, list[str](), "", Over()
    for row in rows:
        if TO_A_MACHINE.search(row.text):
            material.withheld += 1
            continue
        if used + len(row.text) > room:
            material.cut = True
            break
        used += len(row.text)
        material.passages[f"P{len(material.passages) + 1}"] = Found(
            *(company.ticker, announcement.id, row.number, origin, row.kind),
            place_of(row.text, row.kind, above, heading),
            over.now,
        )
        over.add(row.number, row.text, row.kind)
        if row.kind != "table":
            above.append(row.text)
        if row.kind == "heading":
            heading = row.text
    return used


class Over:
    """Goes along a page, and knows what stands over the next line: the nearest heading, the
    nearest line that leads to others, a line without an amount right before it, and the last
    title that names a time. A smaller heading below it, such as "Freight", does not end that
    time."""

    def __init__(self) -> None:
        self._heading: tuple[int, str] | None = None
        self._leads: tuple[int, str] | None = None
        self._timed: tuple[int, str] | None = None
        self._before: tuple[int, str] | None = None

    def add(self, number: int, text: str, kind: str) -> None:
        if kind == "heading":
            self._heading, self._leads = (number, text), None
        elif kind == "text" and text.rstrip().endswith(":"):
            self._leads = (number, text)
        if (kind == "heading" or (kind == "text" and is_label(text))) and names_any_time(text):
            self._timed = (number, text)
        self._before = (number, text) if kind == "text" and is_introduction(text) else None

    @property
    def now(self) -> tuple[tuple[int, str], ...]:
        found = {one for one in (self._timed, self._heading, self._leads, self._before) if one}
        return tuple(sorted(found))


def place_of(text: str, kind: str, above: list[str], heading: str) -> Place:
    """With what leads to it: for a table the lines above it, and for a text without a time the
    heading that gives one, as in `agents/ask/search.py`."""
    if kind == "table":
        return Place(text, True, "\n".join(above[-LEADS_TO:]))
    timed = kind == "text" and names_a_time(heading) and not names_a_time(text)
    return Place(text, False, heading if timed else "")


def add_figures(
    session: Session, material: Material, company: Company, report: Report, settings: Settings
) -> None:
    """The figures that this report was the first to give, and those of a year before."""
    figures = list(figures_of(page_of(session, company, settings)).values())
    numbers = {number for one in figures for number in one.figures}
    own = set(
        session.scalars(
            select(Stored.id).where(Stored.id.in_(numbers), Stored.report_id == report.id)
        )
    )
    ends = [date.fromisoformat(one.end) for one in figures if own & set(one.figures)]
    if not ends:
        return
    end = max(ends)
    for one in figures:
        if date.fromisoformat(one.end) == end or (
            (end - date.fromisoformat(one.end)).days in A_YEAR
        ):
            name = f"F{len(material.figures) + 1}"
            material.figures[name], material.figure_of[name] = one, company.ticker
