from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from floor.agents import runs
from floor.agents.file_page import FilePage, file_page_of
from floor.companies.models import Company
from floor.companies.routes import ERRORS, listed
from floor.core.database import get_engine, get_session
from floor.core.settings import Settings, get_settings
from floor.llm.ask import Asker, asker, off_because

router = APIRouter()


def get_asker(
    engine: Annotated[Engine, Depends(get_engine)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> Asker | None:
    """None when AI is off."""
    return None if off_because(settings) else asker(engine, settings)


def get_start() -> runs.Start:
    return runs.in_background


class Started(BaseModel):
    started: bool
    why_not: str | None


@router.get("/companies/{ticker}/file", responses=ERRORS)
def file_page(
    company: Annotated[Company, Depends(listed)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    version: int | None = None,
) -> FilePage:
    page = file_page_of(session, company, settings, version)
    if page is None:
        raise HTTPException(404, "This company has no such version of its file.")
    return page


@router.post("/companies/{ticker}/file", responses=ERRORS)
def write_file(
    company: Annotated[Company, Depends(listed)],
    session: Annotated[Session, Depends(get_session)],
    engine: Annotated[Engine, Depends(get_engine)],
    settings: Annotated[Settings, Depends(get_settings)],
    ask: Annotated[Asker | None, Depends(get_asker)],
    go: Annotated[runs.Start, Depends(get_start)],
) -> Started:
    """Starts a run and answers at once. It costs money, inside the limits of the ledger."""
    why = runs.why_not(session, company, settings)
    if why or ask is None:
        return Started(started=False, why_not=why)
    number = company.id
    session.rollback()  # no transaction stays open meanwhile
    started = runs.start(engine, settings, ask, number, go)
    return Started(started=started, why_not=None if started else "It is being written already.")
