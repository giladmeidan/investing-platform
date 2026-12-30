from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from floor.companies import store
from floor.core.database import get_session
from floor.core.errors import ErrorAnswer

router = APIRouter()


class CompanyRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ticker: str
    name: str
    market: Literal["US", "IL"]
    reports: Literal["domestic", "foreign", "none"]


@router.get("/companies", responses={503: {"model": ErrorAnswer}})
def companies(session: Annotated[Session, Depends(get_session)]) -> list[CompanyRow]:
    """The companies on the owner's list, in the owner's order."""
    return [CompanyRow.model_validate(company) for company in store.shown(session)]
