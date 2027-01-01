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
from floor.agents.numbers import Place, sentences_of, spans_in, years_alone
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

MOST_OPENING = 500  # characters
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
    used, above, heading = 0, list[str](), ""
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
        )
        if row.kind != "table":
            above.append(row.text)
        if row.kind == "heading":
            heading = row.text
    return used


def place_of(text: str, kind: str, above: list[str], heading: str) -> Place:
    """With what leads to it: for a table the lines above it. A text that names no year gets the
    heading or the opening line that does, because a release says only once which period it is
    about."""
    if kind == "table":
        return Place(text, True, "\n".join(above[-LEADS_TO:]))
    if kind != "text" or years_alone(text):
        return Place(text)
    if years_alone(heading):
        return Place(text, False, heading)
    if opening := next((found for one in above if (found := period_in(one))), ""):
        return Place(text, False, opening)
    timed = names_a_time(heading) and not names_a_time(text)
    return Place(text, False, heading if timed else "")


def period_in(text: str) -> str:
    """ "... today announced its results for the quarter ended June 30, 2026", without the rest."""
    lines = (text[start:end].strip() for start, end in sentences_of(text))
    return next(
        (one for one in lines if years_alone(one) and spans_in(one) and len(one) <= MOST_OPENING),
        "",
    )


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
