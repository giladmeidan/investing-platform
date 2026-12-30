"""The companies in the database."""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from floor.companies.list_file import ListedCompany
from floor.companies.models import Company


def take_in(session: Session, listed: list[ListedCompany]) -> None:
    """Makes the database show exactly this list. A company no longer on it is hidden."""
    known = {company.ticker: company for company in session.scalars(select(Company))}
    for position, item in enumerate(listed, start=1):
        company = known.get(item.ticker) or Company(ticker=item.ticker)
        company.name = item.name
        company.market = item.market
        company.sec_id = item.sec_id
        company.reports = item.reports
        company.position = position
        company.hidden_at = None
        session.add(company)
    session.flush()
    session.execute(
        update(Company)
        .where(Company.ticker.not_in([item.ticker for item in listed]))
        .where(Company.hidden_at.is_(None))
        .values(hidden_at=func.now())
    )


def shown(session: Session) -> Sequence[Company]:
    return session.scalars(
        select(Company).where(Company.hidden_at.is_(None)).order_by(Company.position)
    ).all()


def shown_one(session: Session, ticker: str) -> Company | None:
    return session.scalars(
        select(Company).where(Company.ticker == ticker, Company.hidden_at.is_(None))
    ).one_or_none()
