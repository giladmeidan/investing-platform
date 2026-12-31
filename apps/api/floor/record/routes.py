from __future__ import annotations

import logging
import unicodedata
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from floor.agents.ideas.models import Idea
from floor.companies.routes import ERRORS
from floor.core.database import get_session
from floor.core.settings import Settings, get_settings
from floor.record.look import Stored, look_at, put_end
from floor.record.models import IdeaCheck, IdeaEnd, IdeaFeedback
from floor.record.page import (
    IdeaRecord,
    Opinion,
    Reason,
    RecordPage,
    feedback_by_idea,
    record_of,
    record_page_of,
)

router = APIRouter()
log = logging.getLogger("floor.record")


def get_now() -> datetime:
    return datetime.now(UTC)


Database = Annotated[Session, Depends(get_session)]
Chosen = Annotated[Settings, Depends(get_settings)]
Now = Annotated[datetime, Depends(get_now)]


def with_a_record(number: int, session: Database) -> Idea:
    idea = session.get(Idea, number)
    if idea is None or idea.outcome == "none":
        raise HTTPException(404, "There is no such idea with a record.")
    return idea


Chose = Annotated[Idea, Depends(with_a_record)]


class Ending(BaseModel):
    reason: str


class Checked(BaseModel):
    happened: bool


class Said(BaseModel):
    opinion: Opinion
    reason: Reason | None = None
    note: str = ""


class Kept(BaseModel):
    why_not: str | None  # empty: it is stored


@router.get("/record", responses=ERRORS)
def record(session: Database, settings: Chosen, now: Now) -> RecordPage:
    return record_page_of(session, settings, now.date(), now)


@router.get("/ideas/{number}/record", responses=ERRORS)
def record_of_an_idea(idea: Chose, session: Database, settings: Chosen, now: Now) -> IdeaRecord:
    return record_of(session, idea, settings, now.date(), now)


@router.post("/ideas/{number}/end", responses=ERRORS)
def end_an_idea(idea: Chose, ending: Ending, session: Database, settings: Chosen, now: Now) -> Kept:
    """The owner ends it. When it had ended by itself already, that stays its end."""
    reason = cleaned(ending.reason)
    if not reason:
        return Kept(why_not="Give a reason, so that you know later why you ended it.")
    if why := too_long(reason, settings):
        return Kept(why_not=why)

    def end() -> str | None:
        return ended_by_owner(session, idea, settings, now, "you", reason)

    return stored(session, end)


@router.post("/ideas/{number}/check", responses=ERRORS)
def check_an_idea(
    idea: Chose, checked: Checked, session: Database, settings: Chosen, now: Now
) -> Kept:
    """The owner looked at what only they can check. If it happened, the idea has ended."""

    def check() -> str | None:
        session.add(IdeaCheck(idea_id=idea.id, made_at=now, happened=checked.happened))
        session.flush()
        if checked.happened:
            # When it had ended before, the answer stands beside that end.
            ended_by_owner(session, idea, settings, now, "you_saw", None)
        return None

    return stored(session, check)


@router.post("/ideas/{number}/feedback", responses=ERRORS)
def say_about_an_idea(
    idea: Chose, said: Said, session: Database, settings: Chosen, now: Now
) -> Kept:
    """A new row each time. The same words twice are one."""
    note = cleaned(said.note)
    if why := too_long(note, settings):
        return Kept(why_not=why)

    def say() -> str | None:
        before = feedback_by_idea(session, idea.id).get(idea.id)
        if before and (before[0].opinion, before[0].reason, before[0].note) == (
            *(said.opinion, said.reason, note),
        ):
            return None
        session.add(
            IdeaFeedback(
                idea_id=idea.id, made_at=now, opinion=said.opinion, reason=said.reason, note=note
            )
        )
        return None

    return stored(session, say)


def ended_by_owner(
    session: Session, idea: Idea, settings: Settings, now: datetime, how: str, reason: str | None
) -> str | None:
    """Why not, in words, or None."""
    known = Stored(session, settings)
    look_at(known, idea, now)  # it may have ended by itself on an earlier day
    end = IdeaEnd(idea_id=idea.id, how=how, day=now.date(), found_at=now, reason=reason)
    if not put_end(known, idea, end, now.date()):
        return "It had ended before, and that stays its end. Load the page again to see it."
    look_at(known, idea, now)  # its result, if that is known already
    return None


def stored(session: Session, change: Callable[[], str | None]) -> Kept:
    """No word of the owner gets into the log, also when the database refuses it."""
    try:
        why = change()
        session.commit()
    except (DataError, IntegrityError) as error:
        session.rollback()
        log.error("not stored", extra={"fields": {"why": type(error).__name__}})
        raise HTTPException(500, "It could not be stored.") from None
    return Kept(why_not=why)


def cleaned(text: str) -> str:
    """Lines stay. Signs that nobody sees go, among them one that PostgreSQL cannot hold."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n")
    kept = (one for one in lines if one == "\n" or unicodedata.category(one)[0] != "C")
    return "".join(kept).strip()


def too_long(text: str, settings: Settings) -> str | None:
    most = settings.record_note_characters
    return f"That is too long. It can have {most} characters." if len(text) > most else None
