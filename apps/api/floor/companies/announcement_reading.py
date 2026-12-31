"""Reads a company's announcements and stores them: first the list of them, then the text of each
one that has none yet. All of an announcement's text, or nothing of it.

A text is stored once and never read again. The first reading can take minutes for a company that
files much, so each call ends after a while, says how many are left, and the next one goes on.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from floor.companies.models import (
    Announcement,
    AnnouncementDocument,
    AnnouncementPassage,
    AnnouncementReading,
    Company,
)
from floor.companies.reading import lock
from floor.core.settings import Settings
from floor.sources.announcements import Announcements, Document, Filing
from floor.sources.company_reports import Problem, SourceError

log = logging.getLogger("floor.announcements")

# The next announcement would only meet the same.
SAME_FOR_ALL = ("refused", "no_contact", "unreachable")


@dataclass(frozen=True)
class Outcome:
    problem: Problem | None  # the first one; empty: all that was tried worked
    read: int  # announcements whose text is new here
    left: int  # those still without, that the next reading tries
    of_list: bool = False  # the problem was with the list, so it is not about one announcement


def real_now() -> datetime:
    return datetime.now(UTC)


def refresh(
    session: Session,
    company: Company,
    source: Announcements,
    settings: Settings,
    now: Callable[[], datetime] = real_now,
    clock: Callable[[], float] = time.monotonic,
) -> Outcome:
    """After a problem, what was stored before stays."""
    company_id, sec_id, ticker = company.id, company.sec_id, company.ticker
    if sec_id is None:
        raise ValueError(f"{ticker} files no announcements that we can read")
    until = clock() + settings.announcement_seconds
    held = session.get(AnnouncementReading, company_id)
    since = held.since if held and held.sec_id == sec_id else None
    since = since or now().date() - timedelta(days=settings.announcement_days)
    session.rollback()  # the source can be slow: no transaction stays open meanwhile

    def failed(problem: Problem, why: str) -> None:
        log.warning("announcements failed", extra={"fields": {"ticker": ticker, "why": why}})

    try:
        filings = source.listed(sec_id, since)
        with session.begin():
            lock(session, company_id, sec_id)
            save_list(session, company_id, sec_id, source.source, since, filings, now())
    except (SourceError, DataError, IntegrityError) as error:
        found, why = problem_of(error)
        failed(found, why)
        with session.begin():
            note_reading(session, company_id, sec_id, now(), problem=found)
        left = len(waiting(session, company_id, sec_id, settings, now()))
        return Outcome(found, 0, left, of_list=True)

    problem: Problem | None = None
    read = 0
    for number, (announcement_id, filing) in enumerate(
        waiting(session, company_id, sec_id, settings, now())
    ):
        if number and clock() >= until:
            break
        try:
            documents = source.text(sec_id, filing)
            with session.begin():
                new = save_text(session, announcement_id, documents, now())
            read += new  # only once the database has taken it
        except (SourceError, DataError, IntegrityError) as error:
            found, why = problem_of(error)
            failed(found, why)
            problem = problem or found
            with session.begin():
                note_problem(session, announcement_id, found, now())
            if found in SAME_FOR_ALL:
                break
    if problem in SAME_FOR_ALL:
        with session.begin():
            note_reading(session, company_id, sec_id, now(), problem=problem)
    return Outcome(problem, read, len(waiting(session, company_id, sec_id, settings, now())))


def problem_of(error: SourceError | DataError | IntegrityError) -> tuple[Problem, str]:
    if isinstance(error, SourceError):
        return error.problem, str(error)
    # The values themselves stay out of the log.
    return "odd", f"the database refused it: {type(error).__name__}"


def waiting(
    session: Session, company_id: int, sec_id: int, settings: Settings, now: datetime
) -> list[tuple[int, Filing]]:
    """Those without a text, newest first. Those that went wrong come last, the one tried longest
    ago before the others, so that none holds up another. Each is given up after some days, and
    asked for again later if it was the source that did not answer."""
    again = now - timedelta(days=settings.announcement_again_days)
    rows = session.scalars(
        select(Announcement)
        .where(
            Announcement.company_id == company_id,
            Announcement.sec_id == sec_id,
            Announcement.text_read_at.is_(None),
            or_(
                Announcement.tries < settings.announcement_tries,
                and_(Announcement.problem.in_(SAME_FOR_ALL), Announcement.tried_at <= again),
            ),
        )
        .order_by(
            Announcement.problem.is_not(None),
            Announcement.tried_at,
            Announcement.filed_on.desc(),
            Announcement.number.desc(),
        )
    ).all()
    found = [
        (row.id, Filing(row.number, row.form, row.filed_on, tuple(row.items), row.url))
        for row in rows
    ]
    session.rollback()
    return found


def any_since(session: Session, company: Company, moment: datetime) -> bool:
    """Was the text of an announcement stored after this moment?"""
    found = select(Announcement.id).where(
        Announcement.company_id == company.id,
        Announcement.sec_id == company.sec_id,
        Announcement.text_read_at >= moment,
    )
    return session.scalars(found.limit(1)).first() is not None


def save_list(
    session: Session,
    company_id: int,
    sec_id: int,
    source: str,
    since: date,
    filings: tuple[Filing, ...],
    now: datetime,
) -> None:
    for filing in filings:
        session.execute(
            insert(Announcement)
            .values(
                company_id=company_id,
                source=source,
                sec_id=sec_id,
                number=filing.number,
                form=filing.form,
                filed_on=filing.filed_on,
                items=list(filing.items),
                url=filing.url,
                listed_at=now,
                tries=0,
            )
            .on_conflict_do_nothing()
        )
    note_reading(session, company_id, sec_id, now, problem=None, since=since, read=True)


def note_reading(
    session: Session,
    company_id: int,
    sec_id: int,
    now: datetime,
    problem: Problem | None,
    since: date | None = None,
    read: bool = False,
) -> None:
    """Without `read` no list was read, and the last good reading of this same company stays."""
    held = session.get(AnnouncementReading, company_id)
    if held is None:
        # Of two first readings at once, the second one goes over the first.
        session.execute(
            insert(AnnouncementReading)
            .values(company_id=company_id, sec_id=sec_id, tried_at=now)
            .on_conflict_do_nothing()
        )
        held = session.get_one(AnnouncementReading, company_id)
    if held.sec_id != sec_id:
        held.sec_id, held.since, held.read_at = sec_id, None, None
    held.tried_at, held.problem = now, problem
    if read:
        held.since, held.read_at = since, now


def save_text(
    session: Session, announcement_id: int, documents: tuple[Document, ...], now: datetime
) -> int:
    """1 when it is new. Of two readings at once, the second finds the first one's text."""
    row = held_for_update(session, announcement_id)
    if row.text_read_at is not None:
        return 0
    row.text_read_at = row.tried_at = now
    row.problem = None
    for position, document in enumerate(documents, start=1):
        held = AnnouncementDocument(
            announcement_id=announcement_id,
            position=position,
            kind=document.kind,
            description=document.description,
            url=document.url,
            why_not=document.why_not,
            title=document.title,
            pictures=document.pictures,
            in_pictures=document.in_pictures,
        )
        session.add(held)
        session.flush()
        session.add_all(
            AnnouncementPassage(
                announcement_id=announcement_id,
                number=one.number,
                document_id=held.id,
                kind=one.kind,
                text=one.text,
                anchor=one.anchor,
            )
            for one in document.passages
        )
    return 1


def note_problem(session: Session, announcement_id: int, problem: Problem, now: datetime) -> None:
    row = held_for_update(session, announcement_id)
    if row.text_read_at is not None:
        return
    # Asked twice on one day, the answer is the same. A page that is refused on several days counts
    # too: the list of the same source came each time.
    if problem != "no_contact" and (
        row.tries == 0 or row.tried_at is None or row.tried_at.astimezone(UTC).date() < now.date()
    ):
        row.tries += 1
    row.tried_at, row.problem = now, problem


def held_for_update(session: Session, announcement_id: int) -> Announcement:
    return session.scalars(
        select(Announcement).where(Announcement.id == announcement_id).with_for_update()
    ).one()
