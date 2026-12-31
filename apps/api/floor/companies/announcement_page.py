"""What the app shows of a company's announcements, from what is stored."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from floor.companies.models import (
    Announcement,
    AnnouncementDocument,
    AnnouncementPassage,
    AnnouncementReading,
    Company,
)
from floor.companies.page import ReportLink
from floor.companies.text_page import Finder, ShownPassage, place_in
from floor.companies.text_reading import newest_reports
from floor.core.settings import Settings
from floor.sources.announcements import WhyNot
from floor.sources.company_reports import Problem

# read: all of its pages. partly: not all of them. unreadable: none of them.
# waiting: a next reading tries it. failed: it was given up.
State = Literal["read", "partly", "unreadable", "waiting", "failed"]


class AnnouncementRow(BaseModel):
    number: str
    form: str
    filed_on: date
    items: list[str]  # what an 8-K says it is about; none: not stated
    title: str  # from its own text; empty: none was found
    url: str  # the original
    state: State
    problem: Problem | None  # of the last try, while it has no text


class AnnouncementsRead(BaseModel):
    read_at: datetime | None  # the list of them, last success
    tried_at: datetime
    problem: Problem | None  # what ended the last reading early


class AnnouncementList(BaseModel):
    reading: AnnouncementsRead | None  # empty: never tried
    days: int
    last_report: ReportLink | None
    since_report: list[AnnouncementRow]  # filed on its day or later; without a report: all
    earlier: list[AnnouncementRow]


class ShownDocument(BaseModel):
    position: int
    kind: str  # 8-K, EX-99.1
    description: str
    url: str
    why_not: WhyNot | None
    pictures: int  # on the page, and not read
    in_pictures: bool  # most of its words are, so only the lesser part was read
    passages: int


class AnnouncementPage(BaseModel):
    ticker: str
    name: str
    announcement: AnnouncementRow
    read_at: datetime | None
    documents: list[ShownDocument]
    document: int | None  # the position of the one whose passages these are
    passages: list[ShownPassage]


def announcements_of(
    session: Session, company: Company, today: date, settings: Settings
) -> AnnouncementList:
    reading = session.get(AnnouncementReading, company.id)
    if reading is not None and reading.sec_id != company.sec_id:
        reading = None
    rows = session.scalars(
        select(Announcement)
        .where(
            Announcement.company_id == company.id,
            Announcement.sec_id == company.sec_id,
            Announcement.filed_on >= today - timedelta(days=settings.announcement_days),
        )
        .order_by(Announcement.filed_on.desc(), Announcement.number.desc())
    ).all()
    last = max(
        newest_reports(session, company).values(), key=lambda one: one.filed_on, default=None
    )
    shown = [row_of(row, settings) for row in rows]
    return AnnouncementList(
        reading=AnnouncementsRead.model_validate(reading, from_attributes=True)
        if reading
        else None,
        days=settings.announcement_days,
        last_report=ReportLink.model_validate(last) if last else None,
        since_report=[row for row in shown if last is None or row.filed_on >= last.filed_on],
        earlier=[row for row in shown if last is not None and row.filed_on < last.filed_on],
    )


def row_of(row: Announcement, settings: Settings) -> AnnouncementRow:
    # A press release says it in a headline. The main page often only names the press release.
    titles = [one.title for one in [*row.documents[1:], *row.documents[:1]] if one.title]
    return AnnouncementRow(
        number=row.number,
        form=row.form,
        filed_on=row.filed_on,
        items=row.items,
        title=titles[0] if titles else "",
        url=row.url,
        state=state_of(row, settings),
        problem=row.problem,  # type: ignore[arg-type]  # one of the source's words
    )


def state_of(row: Announcement, settings: Settings) -> State:
    if row.text_read_at is None:
        return "failed" if row.tries >= settings.announcement_tries else "waiting"
    good = sum(one.why_not is None for one in row.documents)
    if good == 0:
        return "unreadable"
    is_whole = good == len(row.documents) and not any(one.in_pictures for one in row.documents)
    return "read" if is_whole else "partly"


def announcement_page_of(
    session: Session, company: Company, number: str, wanted: int | None, settings: Settings
) -> AnnouncementPage | None:
    """Without a wanted page: the first press release that has text, or else the main page."""
    row = session.scalars(
        select(Announcement).where(
            Announcement.company_id == company.id,
            Announcement.sec_id == company.sec_id,
            Announcement.number == number,
        )
    ).first()
    if row is None:
        return None
    counts = {
        document_id: count
        for document_id, count in session.execute(
            select(AnnouncementPassage.document_id, func.count())
            .where(AnnouncementPassage.announcement_id == row.id)
            .group_by(AnnouncementPassage.document_id)
        )
    }
    order = [*row.documents[1:], *row.documents[:1]]
    chosen = next((one for one in order if one.position == wanted), None) or next(
        (one for one in order if one.why_not is None), row.documents[0] if row.documents else None
    )
    return AnnouncementPage(
        ticker=company.ticker,
        name=company.name,
        announcement=row_of(row, settings),
        read_at=row.text_read_at,
        documents=[
            ShownDocument(
                position=one.position,
                kind=one.kind,
                description=one.description,
                url=one.url,
                why_not=one.why_not,  # type: ignore[arg-type]  # checked by the database
                pictures=one.pictures,
                in_pictures=one.in_pictures,
                passages=counts.get(one.id, 0),
            )
            for one in row.documents
        ],
        document=chosen.position if chosen else None,
        passages=passages_of(session, chosen) if chosen else [],
    )


def passages_of(session: Session, document: AnnouncementDocument) -> list[ShownPassage]:
    rows = session.scalars(
        select(AnnouncementPassage)
        .where(AnnouncementPassage.document_id == document.id)
        .order_by(AnnouncementPassage.number)
    ).all()
    finder = Finder((row.number, row.text) for row in rows)
    return [
        ShownPassage(
            number=row.number,
            kind=row.kind,  # type: ignore[arg-type]  # checked by the database
            text=row.text,
            url=place_in(
                document.url,
                row.anchor,
                "" if row.kind == "table" else finder.words(row.number, row.text),
            ),
        )
        for row in rows
    ]
