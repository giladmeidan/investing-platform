from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from floor.companies import reading, store
from floor.companies.models import Company
from floor.companies.page import CompanyPage, page_of
from floor.core.database import get_session
from floor.core.errors import ErrorAnswer
from floor.core.settings import get_settings
from floor.sources.company_reports import CompanyReports, Problem
from floor.sources.sec import company_reports

router = APIRouter()


@lru_cache
def get_company_reports() -> CompanyReports:
    """One for the whole API, because it keeps the pace of the requests."""
    return company_reports(get_settings())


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


def listed(ticker: str, session: Annotated[Session, Depends(get_session)]) -> Company:
    company = store.shown_one(session, ticker)
    if company is None:
        raise HTTPException(404, "This company is not on the list.")
    return company


class Refreshed(BaseModel):
    problem: Problem | None  # empty: it worked


ERRORS: dict[int | str, dict[str, object]] = {
    404: {"model": ErrorAnswer},
    503: {"model": ErrorAnswer},
}


@router.get("/companies/{ticker}", responses=ERRORS)
def company_page(
    company: Annotated[Company, Depends(listed)],
    session: Annotated[Session, Depends(get_session)],
) -> CompanyPage:
    return page_of(session, company, get_settings())


@router.post("/companies/{ticker}/refresh", responses=ERRORS)
def refresh_company(
    company: Annotated[Company, Depends(listed)],
    session: Annotated[Session, Depends(get_session)],
    source: Annotated[CompanyReports, Depends(get_company_reports)],
) -> Refreshed:
    """Reads the company's reports now. Takes as long as the source does."""
    if company.sec_id is None:
        raise HTTPException(409, "This company files no reports with the SEC.")
    return Refreshed(problem=reading.refresh(session, company, source))
