"""What the screens show of a company's file, from what is stored."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from floor.agents.material import LETTERS, MEASURES, PARTS, amount, texts_of, used
from floor.agents.models import CompanyFile, Doing, FileFinding, FileSentence, FileSource
from floor.agents.runs import SAID_OF_BUSY, WORDS, busy, can_go_on, is_running, last_run, why_not
from floor.agents.shapes import SECTIONS, Finding, SecondFinding, Section
from floor.calculations.figures import rest
from floor.companies.models import Company, Figure, ReportPart, ReportPassage
from floor.companies.page import ReportLink, near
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
    doing: Doing | None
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
    period_end: date | None = None  # of the report, where the screen does not say it already
    passage_kind: PassageKind
    text: str
    url: str  # opens the original at or just before it


class AnnouncementSource(BaseModel):
    kind: Literal["announcement"] = "announcement"
    name: str  # its number at the SEC and the passage: unique in an answer
    ticker: str
    number: str  # opens it in the app
    form: str
    filed_on: date
    passage: int
    passage_kind: PassageKind
    text: str
    url: str  # opens the original at or just before the passage


class FigureSource(BaseModel):
    kind: Literal["figure"] = "figure"
    name: str  # such as "Sales, 2025"
    shown: str
    calculated: str | None  # what it gives together with the next one, when no report says it
    start: date
    end: date
    report: ReportLink


class ShownFinding(BaseModel):
    """A sentence that the fact checker did not let stand, and what became of it."""

    section: Section
    text: str
    finding: Finding
    why: str  # the checker's words; empty when it gave no usable answer
    quotes: list[str]  # the words of the passages that it rests on
    rewritten: str | None  # empty: the analyst left it out
    second: SecondFinding | None  # why the new text does not stand either
    second_why: str
    sources: list[PassageSource]


class ShownSentence(BaseModel):
    text: str
    # Who checked what it means. Code: it holds only our own figures. Empty: nobody.
    checked_by: Literal["fact checker", "code"] | None
    quotes: list[str]
    corrected: ShownFinding | None  # what stood there first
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
    checker: str | None  # empty: nobody checked the facts of this version
    left_out: int
    withheld: int
    cost: Decimal
    reports: list[ReportUsed]
    unread: list[ReportNotRead]
    sections: list[ShownSection]
    removed: list[ShownFinding]  # by the fact checker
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
            # In the order they were made, also when the clock was wrong for one of them.
            .order_by(CompanyFile.id.desc())
        )
    ]
    if wanted is not None and wanted not in [one.id for one in versions]:
        return None
    number = wanted if wanted is not None else versions[0].id if versions else None
    return FilePage(
        ticker=company.ticker,
        name=company.name,
        why_not=why_not(session, company, settings)
        or (SAID_OF_BUSY["another"] if busy(session, company.id) == "another" else None),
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
        doing=run.doing,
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

    def passage_of(held: ReportPassage) -> PassageSource:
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

    def source_of(source: FileSource, others: list[FileSource]) -> PassageSource | FigureSource:
        if source.figure:
            return figure_source(source.figure, [one.figure for one in others if one.figure])
        if source.held is None:  # the database allows no such row
            raise ValueError("a source that is nothing")
        return passage_of(source.held)

    def finding_of(one: FileFinding) -> ShownFinding:
        return ShownFinding(
            section=one.section,  # type: ignore[arg-type]  # these three: checked by the database
            text=one.text,
            finding=one.finding,  # type: ignore[arg-type]
            why=one.why,
            quotes=one.quotes,
            rewritten=one.rewritten,
            second=one.second,  # type: ignore[arg-type]
            second_why=one.second_why,
            sources=[passage_of(each.held) for each in one.sources],
        )

    corrected = {one.sentence: finding_of(one) for one in file.findings if one.sentence}

    def sentence_of(one: FileSentence) -> ShownSentence:
        has_passage = any(source.passage is not None for source in one.sources)
        by: Literal["fact checker", "code"] = "fact checker" if has_passage else "code"
        return ShownSentence(
            text=one.text,
            checked_by=by if file.checker else None,
            quotes=one.quotes,
            corrected=corrected.get(one.position),
            sources=[source_of(each, one.sources) for each in one.sources],
        )

    return ShownFile(
        id=file.id,
        made_at=file.made_at,
        prompts=file.prompts,
        answered_by=file.answered_by,
        reader=file.reader,
        writer=file.writer,
        checker=file.checker,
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
                sentences=[sentence_of(one) for one in file.sentences if one.section == section],
            )
            for section in SECTIONS
        ],
        removed=[finding_of(one) for one in file.findings if one.sentence is None],
        newer_reports=not now <= set(reports),
    )


def figure_source(figure: Figure, beside: list[Figure]) -> FigureSource:
    """A stored figure as a source. `beside`: all that the same sentence rests on."""
    words = (MEASURES | PARTS)[figure.measure]
    since = "from the start of the year to the end of " if figure.span == "to_date" else ""
    return FigureSource(
        name=f"{words[0].upper()}{words[1:]}, {since}{figure.label}",
        shown=amount(figure.value, figure.currency),
        calculated=calculated_with(figure, beside),
        start=figure.period_start,
        end=figure.period_end,
        report=ReportLink.model_validate(figure.report),
    )


def calculated_with(whole: Figure, beside: list[Figure]) -> str | None:
    """How a figure that no report gives comes from this one and another beside it. The shorter
    time is the longest that fits, as on the company's page."""
    if whole.measure == "profit_before_tax":
        name = "Operating profit"
        fitting = [
            one
            for one in beside
            if (one.measure, one.span, one.label) == ("other_income", whole.span, whole.label)
        ]
    elif whole.span == "to_date":
        name = "Operating cash flow"
        fitting = [
            one
            for one in beside
            if one.measure == whole.measure
            and one.span != "year"
            and near(one.period_start, whole.period_start)
            and one.period_end < whole.period_end
        ]
    else:
        return None
    if not fitting:
        return None
    part = max(fitting, key=lambda one: one.period_end)
    shown = [
        amount(value, whole.currency)
        for value in (rest(whole.value, part.value), whole.value, part.value)
    ]
    return f"{name}, {whole.label}, is calculated: {shown[0]} is {shown[1]} less {shown[2]}."
