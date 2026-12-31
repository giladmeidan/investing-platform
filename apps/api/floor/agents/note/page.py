"""What the Today screen shows, from what is stored."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from floor.agents.file_page import FigureSource, figure_source
from floor.agents.note.models import DailyNote, NoteEvent, NoteLine, NoteSentence
from floor.agents.note.work import STOPPED
from floor.agents.runs import WORDS
from floor.agents.shapes import Finding
from floor.calculations.figures import growth
from floor.companies.announcement_page import AnnouncementRow, row_of
from floor.companies.models import Announcement
from floor.companies.page import ReportLink
from floor.companies.price_page import is_old
from floor.companies.price_reading import INDEX
from floor.core.settings import Settings
from floor.llm.ledger import cost_of_run
from floor.sources.company_reports import PassageKind
from floor.sources.prices import Currency

SAID = {**WORDS, STOPPED: "The app stopped in the middle of it."}
NAMES = {symbol: name for name, symbol in INDEX.items()}


class Close(BaseModel):
    """Calculated by us from the two closes. `state`: see `note_lines`."""

    name: str  # of the index, or the company
    ticker: str | None  # of a share
    state: Literal["new", "same", "missing"]
    value: Decimal | None
    currency: Currency | None  # empty: points
    day: date | None
    change: float | None  # empty with a value: no close to compare it with
    since: date | None
    source: str | None


class NewReport(BaseModel):
    report: ReportLink
    ticker: str
    name: str


class NewAnnouncement(BaseModel):
    announcement: AnnouncementRow
    ticker: str
    name: str


class AnnouncementSource(BaseModel):
    kind: Literal["announcement"] = "announcement"
    name: str  # its number at the SEC and the passage: unique in a note
    ticker: str
    number: str  # opens it in the app
    form: str
    filed_on: date
    passage: int
    passage_kind: PassageKind
    text: str
    url: str  # opens the original at or just before the passage


class NoteText(BaseModel):
    text: str
    ticker: str
    company: str
    finding: Finding | None  # why it did not stand; empty: it stands
    why: str
    quotes: list[str]
    sources: list[AnnouncementSource | FigureSource]


class ShownNote(BaseModel):
    day: date
    since: date
    made_at: datetime
    late: bool  # made later than on the day after
    state: Literal["quiet", "writing", "written", "failed"]
    why: str | None  # why it has no sentences, in words
    sentences: list[NoteText]
    refused: list[NoteText]
    indexes: list[Close]
    dollar: Close | None
    moves: list[Close]  # the largest, up or down
    more_moves: int  # smaller ones
    without_close: list[str]  # tickers whose market gave no new close
    unpriced: list[str]  # tickers without a price that can be trusted
    reports: list[NewReport]
    announcements: list[NewAnnouncement]
    unread: list[str]  # tickers whose filings could not be read, so something may be missing
    no_filings: list[str]  # tickers that file nothing the app can read
    left_out: int  # sentences of the editor that are about no company with news
    withheld: int
    cut: bool
    cost: Decimal
    prompts: int | None
    answered_by: str | None
    writer: str | None
    checker: str | None


class TodayPage(BaseModel):
    note: ShownNote | None  # empty: there is none, or none for the day asked for
    newest: date | None
    old: bool  # the newest note is older than it should be
    days: list[date]  # of the notes, newest first
    more: int  # older ones that are not in `days`


def today_page_of(
    session: Session, wanted: date | None, today: date, settings: Settings
) -> TodayPage:
    days = list(
        session.scalars(
            select(DailyNote.day).order_by(DailyNote.day.desc()).limit(settings.notes_listed)
        )
    )
    newest = days[0] if days else None
    row = session.scalars(select(DailyNote).where(DailyNote.day == (wanted or newest))).first()
    count = session.scalar(select(func.count()).select_from(DailyNote)) or 0
    return TodayPage(
        note=shown(session, row, settings) if row else None,
        newest=newest,
        old=newest is not None and is_old(newest, today, settings),
        days=days,
        more=count - len(days),
    )


def shown(session: Session, note: DailyNote, settings: Settings) -> ShownNote:
    closes = [(line.kind, close_of(line)) for line in note.lines]
    shares = [close for kind, close in closes if kind == "share"]
    moves = sorted(
        (one for one in shares if one.change is not None), key=lambda one: -abs(one.change or 0)
    )
    texts = [text_of(session, one) for one in note.sentences]
    return ShownNote(
        day=note.day,
        since=note.since,
        made_at=note.made_at,
        late=note.made_at.date() > note.day + timedelta(days=1),
        state=note.state,  # type: ignore[arg-type]  # checked by the database
        why=SAID.get(note.problem, SAID["fault"]) if note.problem else None,
        sentences=[one for one in texts if one.finding is None],
        refused=[one for one in texts if one.finding],
        indexes=[close for kind, close in closes if kind == "index"],
        dollar=next((close for kind, close in closes if kind == "dollar"), None),
        moves=moves[: settings.note_moves],
        more_moves=max(len(moves) - settings.note_moves, 0),
        without_close=[one.ticker or "" for one in shares if one.state == "same"],
        # A first price has nothing to be compared with, so it is no move either.
        unpriced=[
            one.ticker or ""
            for one in shares
            if one.state == "missing" or (one.state == "new" and one.change is None)
        ],
        reports=[
            NewReport(
                report=ReportLink.model_validate(one.report),
                ticker=one.company.ticker,
                name=one.company.name,
            )
            for one in note.events
            if one.report
        ],
        announcements=[
            announced(one, one.announcement, settings) for one in note.events if one.announcement
        ],
        unread=note.unread,
        no_filings=[
            line.symbol for line in note.lines if line.company and line.company.reports == "none"
        ],
        left_out=note.left_out,
        withheld=note.withheld,
        cut=note.cut,
        cost=cost_of_run(session, note.run_id),
        prompts=note.prompts,
        answered_by=note.answered_by,
        writer=note.writer,
        checker=note.checker,
    )


def announced(event: NoteEvent, row: Announcement, settings: Settings) -> NewAnnouncement:
    return NewAnnouncement(
        announcement=row_of(row, settings), ticker=event.company.ticker, name=event.company.name
    )


def close_of(line: NoteLine) -> Close:
    change = growth(line.value, line.base_value) if line.value is not None else None
    name = {"dollar": "US dollar", "index": NAMES.get(line.symbol, line.symbol)}.get(line.kind)
    return Close(
        name=name or (line.company.name if line.company else line.symbol),
        ticker=line.symbol if line.kind == "share" else None,
        state=line.state,  # type: ignore[arg-type]  # these two: checked by the database
        value=line.value,
        currency=line.currency,  # type: ignore[arg-type]
        day=line.day,
        change=None if change is None else float(change),
        since=line.base_day,
        source=line.source,
    )


def text_of(session: Session, row: NoteSentence) -> NoteText:
    figures = [one.figure for one in row.sources if one.figure]
    sources: list[AnnouncementSource | FigureSource] = []
    for one in row.sources:
        if one.held:
            announcement = session.get_one(Announcement, one.held.announcement_id)
            sources.append(
                AnnouncementSource(
                    name=f"{announcement.number} {one.held.number}",
                    ticker=row.company.ticker,
                    number=announcement.number,
                    form=announcement.form,
                    filed_on=announcement.filed_on,
                    passage=one.held.number,
                    passage_kind=one.held.kind,  # type: ignore[arg-type]
                    text=one.held.text,
                    url=one.url or "",
                )
            )
        elif one.figure:
            sources.append(figure_source(one.figure, figures))
    return NoteText(
        text=row.text,
        ticker=row.company.ticker,
        company=row.company.name,
        finding=row.finding,  # type: ignore[arg-type]
        why=row.why,
        quotes=row.quotes,
        sources=sources,
    )
