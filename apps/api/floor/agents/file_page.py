"""What the screens show of a company's file, from what is stored."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from floor.agents.material import LETTERS, MEASURES, amount, texts_of, used
from floor.agents.models import CompanyFile, FileSource
from floor.agents.runs import WORDS, can_go_on, is_running, last_run, why_not
from floor.agents.shapes import SECTIONS, Section
from floor.companies.models import Company, ReportPart
from floor.companies.page import ReportLink
from floor.companies.text_page import finder_of, place_in
from floor.companies.text_reading import Which, newest_reports
from floor.core.settings import Settings
from floor.llm.ledger import cost_of_run
from floor.sources.company_reports import PartName, PassageKind


class RunState(BaseModel):
    """The last run. `interrupted`: the app stopped in the middle of it."""

    state: Literal["running", "done", "failed", "interrupted"]
    why: str | None  # what went wrong, in words
    goes_on: bool  # a new try begins where this one stopped
    steps_done: int
    steps: int | None
    started_at: datetime
    ended_at: datetime | None
    cost: Decimal  # US dollars, as the ledger counts it


class PassageSource(BaseModel):
    kind: Literal["passage"] = "passage"
    name: str  # such as "A12"
    which: Which
    part: PartName
    number: int
    passage_kind: PassageKind
    text: str
    url: str  # opens the original at or just before it


class FigureSource(BaseModel):
    kind: Literal["figure"] = "figure"
    name: str  # such as "Sales, 2025"
    shown: str
    start: date
    end: date
    report: ReportLink


class ShownSentence(BaseModel):
    text: str
    sources: list[PassageSource | FigureSource]


class ShownSection(BaseModel):
    name: Section
    sentences: list[ShownSentence]


class ReportUsed(BaseModel):
    which: Which
    report: ReportLink
    missing: list[PartName]  # parts that the app could not find, so the file lacks them


class ReportNotRead(BaseModel):
    """A newest report of a kind that this file lacks altogether, as things are now."""

    which: Which
    report: ReportLink


class Version(BaseModel):
    id: int
    made_at: datetime


class ShownFile(BaseModel):
    id: int
    made_at: datetime
    prompts: int
    answered_by: str
    reader: str
    writer: str
    left_out: int
    withheld: int
    cost: Decimal
    reports: list[ReportUsed]
    unread: list[ReportNotRead]
    sections: list[ShownSection]
    newer_reports: bool  # the app has read a later report than those of this file


class FilePage(BaseModel):
    ticker: str
    name: str
    why_not: str | None  # why no file can be written now; empty: it can
    one_run_limit: Decimal
    run: RunState | None
    file: ShownFile | None  # the newest one, or the one asked for
    versions: list[Version]  # newest first


def file_page_of(
    session: Session, company: Company, settings: Settings, wanted: int | None
) -> FilePage | None:
    """None when there is no such version."""
    versions = [
        Version(id=number, made_at=made_at)
        for number, made_at in session.execute(
            select(CompanyFile.id, CompanyFile.made_at)
            .where(CompanyFile.company_id == company.id)
            .order_by(CompanyFile.made_at.desc(), CompanyFile.id.desc())
        )
    ]
    if wanted is not None and wanted not in [one.id for one in versions]:
        return None
    number = wanted if wanted is not None else versions[0].id if versions else None
    return FilePage(
        ticker=company.ticker,
        name=company.name,
        why_not=why_not(session, company, settings),
        one_run_limit=settings.ai_one_run_usd,
        run=run_of(session, company),
        file=shown(session, company, number) if number is not None else None,
        versions=versions,
    )


def run_of(session: Session, company: Company) -> RunState | None:
    # The lock is let go after the run's end is written. Asked in this order, a run that ends
    # just now is never taken for one that was interrupted.
    running = is_running(session, company.id)
    run = last_run(session, company.id)
    if run is None:
        return None
    state: Literal["running", "done", "failed", "interrupted"]
    if run.state == "running":
        state = "running" if running else "interrupted"
    else:
        state = "done" if run.state == "done" else "failed"
    return RunState(
        state=state,
        why=WORDS.get(run.problem) if run.problem else None,
        goes_on=state in ("failed", "interrupted") and can_go_on(session, company, run),
        steps_done=run.steps_done,
        steps=run.steps,
        started_at=run.started_at,
        ended_at=run.ended_at,
        cost=cost_of_run(session, run.id),
    )


def shown(session: Session, company: Company, number: int) -> ShownFile:
    file = session.get_one(CompanyFile, number)
    now = {one.id for one in texts_of(session, company)}
    parts = {
        part.id: part.name
        for part in session.scalars(
            select(ReportPart).where(ReportPart.text_id.in_([one.text_id for one in file.texts]))
        )
    }
    reports = {one.text_id: used(session, one.text) for one in file.texts}
    links = {one.text_id: ReportLink.model_validate(one.text.report) for one in file.texts}

    finders = {one.text_id: finder_of(session, one.text_id) for one in file.texts}

    def source_of(source: FileSource) -> PassageSource | FigureSource:
        if source.figure:
            figure = source.figure
            words = MEASURES[figure.measure]
            return FigureSource(
                name=f"{words[0].upper()}{words[1:]}, {figure.label}",
                shown=amount(figure.value, figure.currency),
                start=figure.period_start,
                end=figure.period_end,
                report=ReportLink.model_validate(figure.report),
            )
        held = source.held
        if held is None:  # the database allows no such row
            raise ValueError("a source that is nothing")
        which = reports[held.text_id].which
        words = "" if held.kind == "table" else finders[held.text_id].words(held.number, held.text)
        return PassageSource(
            name=f"{LETTERS[which]}{held.number}",
            which=which,
            part=parts[held.part_id],  # type: ignore[arg-type]  # checked by the database
            number=held.number,
            passage_kind=held.kind,  # type: ignore[arg-type]
            text=held.text,
            url=place_in(links[held.text_id].url, held.anchor, words),
        )

    return ShownFile(
        id=file.id,
        made_at=file.made_at,
        prompts=file.prompts,
        answered_by=file.answered_by,
        reader=file.reader,
        writer=file.writer,
        left_out=file.left_out,
        withheld=file.withheld,
        cost=cost_of_run(session, file.run_id),
        reports=[
            ReportUsed(which=one.which, report=links[number], missing=one.missing)
            for number, one in reports.items()
        ],
        unread=[
            ReportNotRead(which=which, report=ReportLink.model_validate(report))
            for which, report in newest_reports(session, company).items()
            if which not in {one.which for one in reports.values()}
        ],
        sections=[
            ShownSection(
                name=section,
                sentences=[
                    ShownSentence(text=one.text, sources=[source_of(each) for each in one.sources])
                    for one in file.sentences
                    if one.section == section
                ],
            )
            for section in SECTIONS
        ],
        newer_reports=not now <= set(reports),
    )
