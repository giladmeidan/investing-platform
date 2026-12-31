from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from floor.core.database import get_session
from floor.core.errors import ErrorAnswer
from floor.core.settings import Settings, get_settings
from floor.daily.page import FloorPage, floor_page_of, offer_of, waits_of
from floor.daily.plan import is_automatic, make_files, switch, to_write
from floor.daily.work import nudged

router = APIRouter()

ERRORS: dict[int | str, dict[str, object]] = {503: {"model": ErrorAnswer}}


def get_clock() -> datetime:
    return datetime.now(UTC)


def get_nudge() -> Callable[[], None]:
    return nudged.set


Database = Annotated[Session, Depends(get_session)]
Chosen = Annotated[Settings, Depends(get_settings)]
Clock = Annotated[datetime, Depends(get_clock)]
Nudge = Annotated[Callable[[], None], Depends(get_nudge)]


class Asked(BaseModel):
    why_not: str | None  # empty: it was done


@router.get("/floor", responses=ERRORS)
def floor_page(session: Database, settings: Chosen, now: Clock) -> FloorPage:
    """The runs, and what comes next. Nothing here starts one."""
    return floor_page_of(session, settings, now)


@router.post("/floor/automatic", responses=ERRORS)
def set_automatic(on: bool, session: Database, now: Clock, nudge: Nudge) -> Asked:
    switch(session, on, now)
    session.commit()
    nudge()
    return Asked(why_not=None)


@router.post("/floor/files", responses=ERRORS)
def write_files(
    highest: Decimal, session: Database, settings: Chosen, now: Clock, nudge: Nudge
) -> Asked:
    """Has all files written that are missing or behind their reports. `highest` is the cost that
    the owner saw beside the button: without it, or for more than it, nothing begins."""
    companies = to_write(session, settings)
    waits = waits_of(session, settings, now, companies, is_automatic(session, settings))
    offer = offer_of(session, settings, now, companies, waits)
    if offer.why_not or not offer.tickers:
        return Asked(why_not=offer.why_not or "There is no file to write.")
    if offer.highest > highest:
        return Asked(why_not="More files are to be written by now. Look at the new highest cost.")
    try:
        make_files(session, companies, now)
        session.commit()
    except IntegrityError:  # pressed twice at the same moment
        session.rollback()
        return Asked(why_not="They are being written.")
    nudge()
    return Asked(why_not=None)
