"""The API. Only the web app calls it, and only on this computer."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import Depends, FastAPI
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from floor.agents.routes import router as agents
from floor.companies.routes import router as companies
from floor.core.database import get_session
from floor.core.errors import ErrorAnswer, add_error_handlers
from floor.core.logs import set_up_logs
from floor.core.requests import add_request_handling
from floor.core.settings import get_settings
from floor.llm.routes import router as llm


class Health(BaseModel):
    status: Literal["ok"]


def create_app() -> FastAPI:
    settings = get_settings()
    set_up_logs(settings.log_level)
    app = FastAPI(title="The Research Floor", docs_url=None, redoc_url=None)
    add_error_handlers(app)
    add_request_handling(app, settings.host_names)
    app.include_router(companies)
    app.include_router(llm)
    app.include_router(agents)

    @app.get("/health", responses={503: {"model": ErrorAnswer}})
    def health(session: Annotated[Session, Depends(get_session)]) -> Health:
        """Are the API and its database both answering?"""
        session.execute(text("SELECT 1"))
        return Health(status="ok")

    return app


app = create_app()
