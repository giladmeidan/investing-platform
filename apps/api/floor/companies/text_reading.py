"""Reads the text of a company's newest reports and stores it: all of a report's, or nothing.

A report never changes once it is filed: a correction is a report of its own. So a stored text is
not read again, unless our rules for reading changed. Then it becomes a new edition.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from floor.companies.models import (
    Company,
    Report,
    ReportCover,
    ReportPart,
    ReportPassage,
    ReportSecurity,
    ReportText,
    ReportTextTry,
)
from floor.sources import company_reports as source_types
from floor.sources.company_reports import CompanyReports, Problem, SourceError
from floor.sources.report_parts import RULES, family_of

log = logging.getLogger("floor.text")

Which = Literal["annual", "quarterly"]


def newest_reports(session: Session, company: Company) -> dict[Which, Report]:
    """The newest annual report, and the newest quarterly one if it is later.

    Not the corrections (/A): most hold only a part of the report.
    """
    reports = session.scalars(
        select(Report)
        .where(Report.company_id == company.id, Report.sec_id == company.sec_id)
        .order_by(Report.filed_on.desc(), Report.number.desc())
    ).all()
    whole = [report for report in reports if not report.form.endswith("/A")]
    annual = next((one for one in whole if family_of(one.form) != "10-Q"), None)
    quarterly = next((one for one in whole if family_of(one.form) == "10-Q"), None)
    found: dict[Which, Report] = {}
    if annual:
        found["annual"] = annual
    if quarterly and (annual is None or quarterly.filed_on > annual.filed_on):
        found["quarterly"] = quarterly
    return found


def refresh(session: Session, company: Company, source: CompanyReports) -> Problem | None:
    """None when all of it worked. After a problem the text is the one from before."""
    ticker = company.ticker
    waiting = [
        (report.id, report.form, report.url)
        for report in newest_reports(session, company).values()
        if family_of(report.form) and not is_stored(session, report.id)
    ]
    session.rollback()  # the source can be slow: no transaction stays open meanwhile
    problem: Problem | None = None
    for report_id, form, url in waiting:
        failed, why = read_one(session, source, report_id, form, url)
        if failed is None:
            continue
        problem = problem or failed
        log.warning("reading text failed", extra={"fields": {"ticker": ticker, "why": why}})
        with session.begin():
            note(session, report_id, failed)
        if failed in ("refused", "no_contact"):  # the next one would hear the same
            break
    return problem


def read_one(
    session: Session, source: CompanyReports, report_id: int, form: str, url: str
) -> tuple[Problem | None, str]:
    try:
        text = source.text(form, url)
        with session.begin():
            save(session, report_id, text)
        return None, ""
    except SourceError as error:
        return error.problem, str(error)
    except (DataError, IntegrityError) as error:
        # The values themselves stay out of the log.
        return "odd", f"the database refused it: {type(error).__name__}"


def is_stored(session: Session, report_id: int) -> bool:
    """Its passages, and what its first page says of the shares, which T013 added."""
    cover = session.get(ReportCover, report_id)
    return has_text(session, report_id) and cover is not None and cover.rules == RULES


def has_text(session: Session, report_id: int) -> bool:
    return (
        session.scalars(
            select(ReportText.id).where(
                ReportText.report_id == report_id, ReportText.rules == RULES
            )
        ).first()
        is not None
    )


def save(session: Session, report_id: int, text: source_types.ReportText) -> None:
    # Holds the report's row: of two readings at once, the second finds the first one's text.
    session.scalars(select(Report.id).where(Report.id == report_id).with_for_update()).one()
    note(session, report_id, None)
    cover = session.get(ReportCover, report_id)
    if cover is not None and cover.rules != text.rules:
        session.execute(delete(ReportSecurity).where(ReportSecurity.report_id == report_id))
        session.execute(delete(ReportCover).where(ReportCover.report_id == report_id))
        session.expunge(cover)
        cover = None
    if cover is None:
        securities = [
            ReportSecurity(position=position, symbol=one.symbol, title=one.title)
            for position, one in enumerate(text.cover.securities, start=1)
        ]
        session.add(
            ReportCover(
                report_id=report_id,
                shares=text.cover.shares,
                depositary=text.cover.depositary,
                rules=text.rules,
                read_at=datetime.now(UTC),
                securities=securities,
            )
        )
        session.flush()
    if has_text(session, report_id):
        return
    row = ReportText(
        report_id=report_id,
        rules=text.rules,
        characters=text.characters,
        read_at=datetime.now(UTC),
    )
    session.add(row)
    session.flush()
    for part in text.parts:
        held = ReportPart(
            text_id=row.id,
            name=part.name,
            state=part.state,
            heading=part.heading,
            anchor=part.anchor,
        )
        session.add(held)
        session.flush()
        session.add_all(
            ReportPassage(
                text_id=row.id,
                number=one.number,
                part_id=held.id,
                kind=one.kind,
                text=one.text,
                anchor=one.anchor,
            )
            for one in part.passages
        )


def note(session: Session, report_id: int, problem: Problem | None) -> None:
    values = {"tried_at": datetime.now(UTC), "problem": problem}
    session.execute(
        insert(ReportTextTry)
        .values(report_id=report_id, **values)
        .on_conflict_do_update(index_elements=["report_id"], set_=values)
    )
