"""The API. Only the web app calls it, and only on this computer."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from floor.agents.ask.routes import router as ask
from floor.agents.ideas.routes import router as ideas
from floor.agents.routes import router as agents
from floor.agents.scout.routes import router as scout
from floor.companies.routes import router as companies
from floor.core.database import get_session
from floor.core.errors import ErrorAnswer, add_error_handlers
from floor.core.logs import set_up_logs
from floor.core.requests import add_request_handling
from floor.core.settings import get_settings
from floor.daily import work
from floor.daily.routes import router as daily
from floor.llm.routes import router as llm
from floor.record.routes import router as record


class Health(BaseModel):
    status: Literal["ok"]


@asynccontextmanager
async def runs_by_itself(app: FastAPI) -> AsyncIterator[None]:
    stop = work.in_background()
    yield
    stop.set()
    work.nudged.set()


def create_app(by_itself: bool = False) -> FastAPI:
    """With `by_itself` it also does the daily runs, as long as it is served."""
    settings = get_settings()
    set_up_logs(settings.log_level)
    app = FastAPI(
        title="The Research Floor",
        docs_url=None,
        redoc_url=None,
        lifespan=runs_by_itself if by_itself else None,
    )
    add_error_handlers(app)
    add_request_handling(app, settings.host_names)
    app.include_router(companies)
    app.include_router(llm)
    app.include_router(agents)
    app.include_router(ideas)
    app.include_router(record)
    app.include_router(daily)
    app.include_router(ask)
    app.include_router(scout)

    @app.get("/health", responses={503: {"model": ErrorAnswer}})
    def health(session: Annotated[Session, Depends(get_session)]) -> Health:
        """Are the API and its database both answering?"""
        session.execute(text("SELECT 1"))
        return Health(status="ok")

    return app


app = create_app(by_itself=True)
