"""Reads a company's reports and stores what they say: all of a reading, or nothing of it."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from floor.companies.models import Company, Figure, Report, ReportReading
from floor.sources import company_reports as source_types
from floor.sources.company_reports import CompanyReports, Problem, Reading, SourceError

log = logging.getLogger("floor.reading")


def refresh(session: Session, company: Company, source: CompanyReports) -> Problem | None:
    """None when it worked. After a problem the figures are the ones from before."""
    company_id, sec_id, ticker = company.id, company.sec_id, company.ticker
    if sec_id is None:
        raise ValueError(f"{ticker} has no reports to read")
    session.rollback()  # the source can be slow: no transaction stays open meanwhile
    problem: Problem | None = None
    try:
        reading = source.read(sec_id)
        with session.begin():
            save(session, company_id, sec_id, source.source, reading)
    except (DataError, IntegrityError) as error:
        # The values themselves stay out of the log.
        problem = "odd"
        fields = {"ticker": ticker, "why": f"the database refused it: {type(error).__name__}"}
        log.warning("reading failed", extra={"fields": fields})
        with session.begin():
            save_problem(session, company_id, sec_id, problem)
    except SourceError as error:
        problem = error.problem
        log.warning("reading failed", extra={"fields": {"ticker": ticker, "why": str(error)}})
        with session.begin():
            save_problem(session, company_id, sec_id, problem)
    return problem


def lock(session: Session, company_id: int, sec_id: int) -> None:
    """Two readings of one company are stored one after the other."""
    now = session.scalars(
        select(Company.sec_id).where(Company.id == company_id).with_for_update()
    ).one()
    if now != sec_id:
        raise SourceError("odd", "the company list changed during the reading")


def save(session: Session, company_id: int, sec_id: int, source: str, reading: Reading) -> None:
    lock(session, company_id, sec_id)
    now = datetime.now(UTC)
    held = {
        key_of(figure): figure
        for figure in session.scalars(
            select(Figure).join(Figure.report).where(Figure.company_id == company_id)
        )
        if figure.report.sec_id == sec_id and figure.report.source == source
    }
    refuse_a_step_back(list(held.values()), reading)

    numbers = save_reports(session, company_id, sec_id, source, reading, now)
    session.execute(  # what is still true is set back to current below
        update(Figure)
        .where(Figure.company_id == company_id, Figure.replaced_at.is_(None))
        .values(replaced_at=now)
        .execution_options(synchronize_session="fetch")
    )
    for figure in reading.figures:
        key = (
            *(figure.report.number, figure.measure, figure.span),
            *(figure.start, figure.end, figure.currency, figure.value),
        )
        row = held.get(key)
        if row is None:
            row = Figure(
                company_id=company_id,
                report_id=numbers[figure.report.number],
                measure=figure.measure,
                span=figure.span,
                period_start=figure.start,
                period_end=figure.end,
                value=figure.value,
                currency=figure.currency,
                replaced_at=None if figure.current else now,
            )
            session.add(row)
        elif figure.current:
            row.replaced_at = None
        row.label = figure.label
        row.stated_until = figure.stated_until
        row.read_at = now
    session.execute(
        upsert_reading(
            company_id,
            sec_id=sec_id,
            company_name=reading.company,
            coverage=reading.coverage,
            read_at=now,
            tried_at=now,
            problem=None,
        )
    )


def key_of(row: Figure) -> tuple[object, ...]:
    return (
        *(row.report.number, row.measure, row.span),
        *(row.period_start, row.period_end, row.currency, row.value),
    )


def refuse_a_step_back(held: list[Figure], reading: Reading) -> None:
    """An answer that lost years we already have is a broken answer, not news."""
    if reading.coverage == "unsupported":  # the company changed its accounting taxonomy
        return
    for span in ("year", "quarter"):
        known = [row.period_end for row in held if row.span == span and row.replaced_at is None]
        read = [figure.end for figure in reading.figures if figure.span == span]
        if known and (not read or max(read) < max(known) - timedelta(days=7)):
            raise SourceError("odd", f"the newest {span} is gone from the answer")


def save_reports(
    session: Session, company_id: int, sec_id: int, source: str, reading: Reading, now: datetime
) -> dict[str, int]:
    """The database's ids of all reports of this reading, by the source's number."""
    found: dict[str, source_types.Report] = {report.number: report for report in reading.reports}
    found |= {figure.report.number: figure.report for figure in reading.figures}
    numbers = {}
    for report in found.values():
        values = {
            "form": report.form,
            "filed_on": report.filed_on,
            "period_end": report.period_end,
            "url": report.url,
            "read_at": now,
        }
        key = {
            "company_id": company_id,
            "source": source,
            "sec_id": sec_id,
            "number": report.number,
        }
        numbers[report.number] = session.scalars(
            insert(Report)
            .values(**key, **values)
            .on_conflict_do_update(index_elements=list(key), set_=values)
            .returning(Report.id)
        ).one()
    return numbers


def save_problem(session: Session, company_id: int, sec_id: int, problem: Problem) -> None:
    now = datetime.now(UTC)
    held = session.get(ReportReading, company_id)
    if held is not None and held.sec_id == sec_id:  # keep what the last good reading said
        held.tried_at = now
        held.problem = problem
        return
    session.execute(
        upsert_reading(
            company_id,
            sec_id=sec_id,
            company_name=None,
            coverage=None,
            read_at=None,
            tried_at=now,
            problem=problem,
        )
    )


def upsert_reading(company_id: int, **values: object):  # type: ignore[no-untyped-def]
    return (
        insert(ReportReading)
        .values(company_id=company_id, **values)
        .on_conflict_do_update(index_elements=["company_id"], set_=values)
    )
