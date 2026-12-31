from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from floor.companies import (
    announcement_reading,
    news_reading,
    price_reading,
    reading,
    store,
    text_reading,
)
from floor.companies.announcement_page import (
    AnnouncementList,
    AnnouncementPage,
    announcement_page_of,
    announcements_of,
)
from floor.companies.models import Company
from floor.companies.news_page import NewsPage, news_page_of
from floor.companies.page import CompanyPage, page_of
from floor.companies.price_page import PricePage, RowPrice, Span, price_page_of, row_price_of
from floor.companies.text_page import TextPage, TextState, states_of, text_page_of
from floor.companies.text_reading import Which
from floor.companies.valuation_page import ValuationPage, valuation_page_of
from floor.core.database import get_session
from floor.core.errors import ErrorAnswer
from floor.core.once import once
from floor.core.settings import get_settings
from floor.sources import yahoo
from floor.sources.announcements import Announcements
from floor.sources.company_reports import CompanyReports, PartName, Problem
from floor.sources.news import News, NewsProblem
from floor.sources.news_readers import news_reader
from floor.sources.prices import Currency, PriceProblem, Prices
from floor.sources.sec import company_reports
from floor.sources.sec_announcements import announcements as announcements_from

router = APIRouter()


@once
def get_company_reports() -> CompanyReports:
    """One for the whole API, because it keeps the pace of the requests."""
    return company_reports(get_settings())


@once
def get_announcements() -> Announcements:
    """Through the reader of the reports, so that the SEC sees one pace."""
    return announcements_from(get_settings(), get_company_reports())


@once
def get_prices() -> Prices:
    """One for the whole API, for the same reason."""
    return yahoo.prices(get_settings())


@once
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


class AnnouncementsRefreshed(BaseModel):
    problem: Problem | None  # empty: it worked
    read: int  # announcements whose text is new here
    left: int  # announcements still without a text, which the next refresh goes on with


@router.post("/companies/{ticker}/announcements/refresh", responses=ERRORS)
def refresh_announcements(
    company: Annotated[Company, Depends(listed)],
    session: Annotated[Session, Depends(get_session)],
    source: Annotated[Announcements, Depends(get_announcements)],
) -> AnnouncementsRefreshed:
    """Reads the list, and the text of what is new for as long as one refresh may take."""
    if company.sec_id is None:
        raise HTTPException(409, "This company files no announcements with the SEC.")
    outcome = announcement_reading.refresh(session, company, source, get_settings())
    return AnnouncementsRefreshed(problem=outcome.problem, read=outcome.read, left=outcome.left)


@router.get("/companies/{ticker}/announcements", responses=ERRORS)
def announcement_list(
    company: Annotated[Company, Depends(listed)],
    session: Annotated[Session, Depends(get_session)],
    today: Annotated[date, Depends(get_today)],
) -> AnnouncementList:
    return announcements_of(session, company, today, get_settings())


@router.get("/companies/{ticker}/announcements/{number}", responses=ERRORS)
def announcement_page(
    company: Annotated[Company, Depends(listed)],
    session: Annotated[Session, Depends(get_session)],
    number: str,
    document: int | None = None,
) -> AnnouncementPage:
    page = announcement_page_of(session, company, number, document, get_settings())
    if page is None:
        raise HTTPException(404, "This announcement is not here.")
    return page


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


@router.post("/indexes/refresh", responses={503: {"model": ErrorAnswer}})
def refresh_indexes(
    session: Annotated[Session, Depends(get_session)],
    source: Annotated[Prices, Depends(get_prices)],
) -> PricesRefreshed:
    """The S&P 500 and the TA-125, against which an idea will be measured."""
    return PricesRefreshed(problem=price_reading.refresh_indexes(session, source, get_settings()))


@router.get("/companies/{ticker}/valuation", responses=ERRORS)
def valuation_page(
    company: Annotated[Company, Depends(listed)],
    session: Annotated[Session, Depends(get_session)],
    today: Annotated[date, Depends(get_today)],
) -> ValuationPage:
    """How many years of profit the share's price is, and was at the end of the last years."""
    return valuation_page_of(session, company, today, get_settings())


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
