from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from floor.agents.ideas import runs
from floor.agents.ideas.models import Idea
from floor.agents.ideas.page import IdeaCard, IdeaPanel, IdeaRow, card_of, ideas_of, panel_of
from floor.agents.routes import Started, get_asker, get_start
from floor.agents.runs import Start
from floor.companies.models import Company
from floor.companies.routes import ERRORS, get_today, listed
from floor.core.database import get_engine, get_session
from floor.core.errors import ErrorAnswer
from floor.core.settings import Settings, get_settings
from floor.llm.ask import Asker

router = APIRouter()


@router.get("/ideas", responses={503: {"model": ErrorAnswer}})
def ideas(session: Annotated[Session, Depends(get_session)]) -> list[IdeaRow]:
    return ideas_of(session)


@router.get("/ideas/{number}", responses=ERRORS)
def idea_card(
    number: int,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> IdeaCard:
    idea = session.get(Idea, number)
    if idea is None:
        raise HTTPException(404, "There is no such idea.")
    return card_of(session, idea, settings)


@router.get("/companies/{ticker}/idea", responses=ERRORS)
def idea_panel(
    company: Annotated[Company, Depends(listed)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    today: Annotated[date, Depends(get_today)],
) -> IdeaPanel:
    return panel_of(session, company, settings, today)


@router.post("/companies/{ticker}/idea", responses=ERRORS)
def look_for_an_idea(
    company: Annotated[Company, Depends(listed)],
    session: Annotated[Session, Depends(get_session)],
    engine: Annotated[Engine, Depends(get_engine)],
    settings: Annotated[Settings, Depends(get_settings)],
    ask: Annotated[Asker | None, Depends(get_asker)],
    go: Annotated[Start, Depends(get_start)],
    today: Annotated[date, Depends(get_today)],
) -> Started:
    """Starts a look and answers at once. It costs money, inside the limits of the ledger."""
    why = runs.why_not(session, company, settings, today)
    if why or ask is None:
        return Started(started=False, why_not=why)
    number = company.id
    session.rollback()  # no transaction stays open meanwhile
    busy = runs.start(engine, settings, ask, number, today, go)
    return Started(started=busy is None, why_not=runs.SAID_OF_BUSY[busy] if busy else None)
