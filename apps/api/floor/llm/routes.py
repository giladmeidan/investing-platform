from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from floor.core.database import get_session
from floor.core.errors import ErrorAnswer
from floor.core.settings import Settings, get_settings
from floor.llm.page import Activity, activity_of

router = APIRouter()


def get_now() -> datetime:
    return datetime.now(UTC)


@router.get("/activity", responses={503: {"model": ErrorAnswer}})
def activity(
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    now: Annotated[datetime, Depends(get_now)],
) -> Activity:
    """The calls to AI models and what they cost. Nothing here can make one."""
    return activity_of(session, settings, now)
