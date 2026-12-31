from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from floor.agents.scout.page import ScoutPage, scout_page_of
from floor.companies.routes import ERRORS
from floor.core.database import get_session
from floor.core.settings import Settings, get_settings

router = APIRouter()


def get_now() -> datetime:
    return datetime.now(UTC)


@router.get("/scout", responses=ERRORS)
def scout_page(
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    now: Annotated[datetime, Depends(get_now)],
) -> ScoutPage:
    """What the floor looked at by itself. Nothing here starts a look."""
    return scout_page_of(session, settings, now)
