"""What a daily note tells, put together by code from what is stored. No model takes part.

A note is about one trading day: the last one with a close, in one market or both, that is over
in both. It tells of what no
note told before, so after a pause one note covers all of it, and a price that came late is told
in the next one.
"""

from __future__ import annotations

import uuid
from collections.abc import Collection, Sequence
from datetime import date, datetime, timedelta
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from floor.agents.note.models import DailyNote, NoteEvent, NoteLine
from floor.calculations.prices import on_or_before
from floor.companies import store
from floor.companies.models import Announcement, Company, Report
from floor.companies.price_reading import DOLLAR, INDEX, current, series_of
from floor.core.settings import Settings

# closed: no market has a close that no note told of. no_closes: we cannot know, because an index
# could not be read.
NoNote = Literal["closed", "no_closes"]
DAY = timedelta(days=1)


def make(
    session: Session, settings: Settings, before: date, now: datetime, read: Collection[int]
) -> DailyNote | NoNote:
    """The note, without the editor's sentences. `before`: closes of this day and later wait for
    the next one, because the other market may still be open. `read`: the companies whose lists
    of filings came from the SEC in this run."""
    last = session.scalars(
        select(DailyNote).where(DailyNote.day < before).order_by(DailyNote.day.desc()).limit(1)
    ).first()
    days = sorted(
        {one.day for symbol in INDEX.values() for one in current(session, symbol)}
        & {before - DAY * back for back in range(1, settings.price_gap_days + 1)}
    )
    problems = [
        series is None or series.problem is not None
        for series in (series_of(session, symbol) for symbol in INDEX.values())
    ]
    if not days or all(problems):
        return "no_closes"
    day = days[-1]
    if last and day <= last.day:
        return "no_closes" if any(problems) else "closed"
    since = last.day if last else days[-2] if len(days) > 1 else day - DAY
    companies = store.shown(session)
    note = DailyNote(
        day=day,
        since=since,
        made_at=now,
        unread=[one.ticker for one in companies if one.reports != "none" and one.id not in read],
        state="quiet",
        run_id=uuid.uuid4().hex,
        withheld=0,
        left_out=0,
        cut=False,
    )
    note.lines = lines_of(session, settings, companies, before, since)
    note.events = events_of(session, settings, companies, since, day)
    session.add(note)
    session.flush()
    return note


def lines_of(
    session: Session, settings: Settings, companies: Sequence[Company], before: date, since: date
) -> list[NoteLine]:
    lines = [line_of(session, settings, "index", one, before, since) for one in INDEX.values()]
    lines.append(line_of(session, settings, "dollar", DOLLAR, before, since))
    for company in companies:
        line = line_of(session, settings, "share", company.ticker, before, since)
        line.company_id = company.id
        lines.append(line)
    for position, line in enumerate(lines, start=1):
        line.position = position
    return lines


def line_of(
    session: Session, settings: Settings, kind: str, symbol: str, before: date, since: date
) -> NoteLine:
    line = NoteLine(kind=kind, symbol=symbol, state="missing")
    series = series_of(session, symbol)
    closes = [one for one in current(session, symbol) if one.day < before]
    if series is None or not closes:
        return line
    # What an earlier note told of it. A rate or a price can come a day later than the others.
    told = session.scalar(
        select(func.max(NoteLine.day)).where(
            NoteLine.kind == kind, NoteLine.symbol == symbol, NoteLine.day < before
        )
    )
    known = told or since
    newest = closes[-1]
    if kind == "dollar" and told is None and len(closes) > 1:
        known = closes[-2].day  # its day is not yet that of the markets
    if newest.day <= known and series.problem:
        return line  # nobody knows whether there is a newer one
    line.state = "new" if newest.day > known else "same"
    line.value, line.day = newest.value, newest.day
    line.currency = None if kind == "index" else series.currency
    line.source, line.read_at = series.source, series.read_at
    base = on_or_before(closes, known, settings.price_gap_days)
    if line.state == "new" and base:
        line.base_value, line.base_day = base.value, base.day
    return line


def events_of(
    session: Session, settings: Settings, companies: Sequence[Company], since: date, day: date
) -> list[NoteEvent]:
    """Announcements and reports up to the day of the note that no note told of. A filing that
    was read late is still told, but the first note is not about a whole year, and neither is a
    company new on the list."""
    first = session.scalar(select(func.min(DailyNote.since)))
    found: list[NoteEvent] = []
    for company in companies:
        known = known_up_to(session, company, since)
        after = max(first, known - DAY * settings.note_late_days) if first else since
        announcements = session.scalars(
            select(Announcement)
            .where(
                Announcement.company_id == company.id,
                Announcement.sec_id == company.sec_id,
                Announcement.filed_on > after,
                Announcement.filed_on <= day,
                Announcement.id.not_in(
                    select(NoteEvent.announcement_id).where(NoteEvent.announcement_id.is_not(None))
                ),
            )
            .order_by(Announcement.filed_on, Announcement.number)
        )
        reports = session.scalars(
            select(Report)
            .where(
                Report.company_id == company.id,
                Report.sec_id == company.sec_id,
                Report.filed_on > after,
                Report.filed_on <= day,
                Report.id.not_in(
                    select(NoteEvent.report_id).where(NoteEvent.report_id.is_not(None))
                ),
            )
            .order_by(Report.filed_on, Report.number)
        )
        found += [NoteEvent(company_id=company.id, report_id=one.id) for one in reports]
        found += [NoteEvent(company_id=company.id, announcement_id=one.id) for one in announcements]
    for position, event in enumerate(found, start=1):
        event.position = position
    return found


def known_up_to(session: Session, company: Company, since: date) -> date:
    """The day of the last note for which its filings could be read. All later ones said that
    something may be missing, so it is still to be told."""
    notes = session.execute(
        select(DailyNote.since, DailyNote.unread)
        .where(DailyNote.day <= since)
        .order_by(DailyNote.day.desc())
    )
    for before, unread in notes:
        if company.ticker not in unread:
            break
        since = before
    return since
