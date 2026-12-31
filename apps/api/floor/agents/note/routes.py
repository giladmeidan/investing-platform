from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from floor.agents.note.page import TodayPage, today_page_of
from floor.companies.routes import ERRORS, get_today
from floor.core.database import get_session
from floor.core.settings import Settings, get_settings

router = APIRouter()


@router.get("/today", responses=ERRORS)
def today_page(
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    today: Annotated[date, Depends(get_today)],
    day: date | None = None,
) -> TodayPage:
    """The newest daily note, or the one about this trading day. Nothing here makes one."""
    return today_page_of(session, day, today, settings)
