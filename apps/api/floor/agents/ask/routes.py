from __future__ import annotations

import unicodedata
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from floor.agents.ask import work
from floor.agents.ask.models import AskQuestion
from floor.agents.ask.page import AskPage, ask_page_of, why_not
from floor.agents.routes import get_start
from floor.agents.runs import Start
from floor.agents.shapes import Line
from floor.companies.routes import ERRORS
from floor.core.database import get_engine, get_session
from floor.core.settings import Settings, get_settings
from floor.llm.ask import Asker, off_because

router = APIRouter()
Database = Annotated[Session, Depends(get_session)]
Chosen = Annotated[Settings, Depends(get_settings)]


def get_question_asker(
    engine: Annotated[Engine, Depends(get_engine)], settings: Chosen
) -> Asker | None:
    """None when AI is off."""
    return None if off_because(settings) else work.asker_for(engine, settings)


class NewQuestion(BaseModel):
    question: Line


class Taken(BaseModel):
    why_not: str | None  # empty: it is being answered
    problem: Literal["empty", "long", "busy", "off"] | None = None


@router.get("/ask", responses=ERRORS)
def ask_page(session: Database, settings: Chosen, hidden: bool = False) -> AskPage:
    return ask_page_of(session, settings, hidden)


@router.post("/ask", responses=ERRORS)
def ask_the_floor(
    new: NewQuestion,
    session: Database,
    engine: Annotated[Engine, Depends(get_engine)],
    settings: Chosen,
    ask: Annotated[Asker | None, Depends(get_question_asker)],
    go: Annotated[Start, Depends(get_start)],
) -> Taken:
    """Starts the answer and does not wait for it. It costs money, inside the limits."""
    most = settings.ask_question_characters
    # Pasted Hebrew often holds marks for its direction, which nobody sees.
    asked = "".join(one for one in new.question if unicodedata.category(one) != "Cf").strip()
    if not asked or not asked.isprintable():
        return Taken(why_not="There is no question in it.", problem="empty")
    if len(asked) > most:
        why_not_long = f"The question is too long. It can have {most} characters."
        return Taken(why_not=why_not_long, problem="long")
    why = why_not(session, settings)
    if why or ask is None:
        return Taken(why_not=why, problem="off")
    session.rollback()  # no transaction stays open meanwhile
    number = work.start(engine, settings, ask, asked, go)
    return Taken(why_not=None) if number else Taken(why_not=work.BUSY, problem="busy")


@router.post("/ask/{number}/hidden", responses=ERRORS)
def hide_question(number: str, hidden: bool, session: Database) -> Taken:
    """Out of sight or back. Nothing is deleted."""
    row = session.get(AskQuestion, number)
    if row is None:
        raise HTTPException(404, "There is no such question.")
    row.hidden_at = datetime.now(UTC) if hidden else None
    session.commit()
    return Taken(why_not=None)
