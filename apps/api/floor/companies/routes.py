from __future__ import annotations

from datetime import UTC, date, datetime
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from floor.companies import news_reading, price_reading, reading, store, text_reading
from floor.companies.models import Company
from floor.companies.news_page import NewsPage, news_page_of
from floor.companies.page import CompanyPage, page_of
from floor.companies.price_page import PricePage, RowPrice, Span, price_page_of, row_price_of
from floor.companies.text_page import TextPage, TextState, states_of, text_page_of
from floor.companies.text_reading import Which
from floor.core.database import get_session
from floor.core.errors import ErrorAnswer
from floor.core.settings import get_settings
from floor.sources import yahoo
from floor.sources.company_reports import CompanyReports, PartName, Problem
from floor.sources.news import News, NewsProblem
from floor.sources.news_readers import news_reader
from floor.sources.prices import Currency, PriceProblem, Prices
from floor.sources.sec import company_reports

router = APIRouter()


@lru_cache
def get_company_reports() -> CompanyReports:
    """One for the whole API, because it keeps the pace of the requests."""
    return company_reports(get_settings())


@lru_cache
def get_prices() -> Prices:
    """One for the whole API, for the same reason."""
    return yahoo.prices(get_settings())


@lru_cache
def get_news() -> News:
    """One for the whole API, for the same reason."""
    return news_reader(get_settings())


def get_today() -> date:
    return datetime.now(UTC).date()


class CompanyRow(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    ticker: str
    name: str
    market: Literal["US", "IL"]
    reports: Literal["domestic", "foreign", "none"]
    price: RowPrice | None = None  # empty: none was read yet


@router.get("/companies", responses={503: {"model": ErrorAnswer}})
def companies(
    session: Annotated[Session, Depends(get_session)],
    today: Annotated[date, Depends(get_today)],
) -> list[CompanyRow]:
    """The companies on the owner's list, in the owner's order."""
    rows = []
    for company in store.shown(session):
        row = CompanyRow.model_validate(company)
        row.price = row_price_of(session, company, today, get_settings())
        rows.append(row)
    return rows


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


@router.post("/companies/{ticker}/texts/refresh", responses=ERRORS)
def refresh_texts(
    company: Annotated[Company, Depends(listed)],
    session: Annotated[Session, Depends(get_session)],
    source: Annotated[CompanyReports, Depends(get_company_reports)],
) -> Refreshed:
    """Reads the text of the newest reports that the last reading of the figures listed."""
    if company.sec_id is None:
        raise HTTPException(409, "This company files no reports with the SEC.")
    return Refreshed(problem=text_reading.refresh(session, company, source))


@router.get("/companies/{ticker}/texts", responses=ERRORS)
def texts(
    company: Annotated[Company, Depends(listed)],
    session: Annotated[Session, Depends(get_session)],
) -> list[TextState]:
    """The reports that can be read in the app. None is listed before the figures were read."""
    return states_of(session, company)


@router.get("/companies/{ticker}/texts/{which}", responses=ERRORS)
def text_page(
    company: Annotated[Company, Depends(listed)],
    session: Annotated[Session, Depends(get_session)],
    which: Which,
    part: PartName | None = None,
) -> TextPage:
    return text_page_of(session, company, which, part)


@router.get("/companies/{ticker}/prices", responses=ERRORS)
def price_page(
    company: Annotated[Company, Depends(listed)],
    session: Annotated[Session, Depends(get_session)],
    today: Annotated[date, Depends(get_today)],
    span: Span = "year",
    currency: Currency | None = None,
) -> PricePage:
    """Without a currency: the share's own."""
    return price_page_of(session, company, currency, span, today, get_settings())


class PricesRefreshed(BaseModel):
    problem: PriceProblem | None  # empty: it worked


@router.post("/companies/{ticker}/prices/refresh", responses=ERRORS)
def refresh_prices(
    company: Annotated[Company, Depends(listed)],
    session: Annotated[Session, Depends(get_session)],
    source: Annotated[Prices, Depends(get_prices)],
) -> PricesRefreshed:
    ticker = company.ticker
    return PricesRefreshed(
        problem=price_reading.refresh(
            *(session, ticker, source.source, lambda: source.share(ticker)),
            settings=get_settings(),
        )
    )


@router.post("/dollar/refresh", responses={503: {"model": ErrorAnswer}})
def refresh_dollar(
    session: Annotated[Session, Depends(get_session)],
    source: Annotated[Prices, Depends(get_prices)],
) -> PricesRefreshed:
    """The dollar-shekel rate, which every conversion uses."""
    return PricesRefreshed(
        problem=price_reading.refresh(
            *(session, price_reading.DOLLAR, source.source, source.dollar),
            settings=get_settings(),
        )
    )


@router.get("/companies/{ticker}/news", responses=ERRORS)
def news_page(
    company: Annotated[Company, Depends(listed)],
    session: Annotated[Session, Depends(get_session)],
    today: Annotated[date, Depends(get_today)],
) -> NewsPage:
    return news_page_of(session, company, today, get_settings())


class NewsRefreshed(BaseModel):
    problem: NewsProblem | None  # empty: it worked


@router.post("/companies/{ticker}/news/refresh", responses=ERRORS)
def refresh_news(
    company: Annotated[Company, Depends(listed)],
    session: Annotated[Session, Depends(get_session)],
    source: Annotated[News, Depends(get_news)],
) -> NewsRefreshed:
    return NewsRefreshed(problem=news_reading.refresh(session, company, source))
