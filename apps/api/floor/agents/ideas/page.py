"""What the screens show of ideas, from what is stored."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from floor.agents.file_page import AnnouncementSource, FigureSource, PassageSource, figure_source
from floor.agents.ideas import models, runs
from floor.agents.ideas.models import Doing, Idea, IdeaSentence
from floor.agents.ideas.prompts import test_words
from floor.agents.ideas.shapes import Frame, Holds, ItemFinding, Kind, MadeTest, Part, Verdict
from floor.agents.material import LETTERS
from floor.companies.models import (
    Announcement,
    AnnouncementDocument,
    AnnouncementPassage,
    Company,
    Figure,
    ReportPart,
    ReportPassage,
    ReportText,
)
from floor.companies.page import ReportLink
from floor.companies.text_page import Finder, finder_of, place_in
from floor.companies.text_reading import Which
from floor.core.settings import Settings
from floor.llm.ledger import cost_of_run
from floor.sources.prices import Currency

Outcome = Verdict | Literal["none"]


class IdeaRunState(BaseModel):
    """The last look. `interrupted`: the app stopped in the middle of it."""

    state: Literal["running", "done", "failed", "interrupted"]
    why: str | None  # what went wrong, in words
    goes_on: bool  # a new try begins where this one stopped
    doing: Doing | None
    steps_done: int  # of the checks at the end
    steps: int | None  # empty: not known yet
    started_at: datetime
    cost: Decimal  # US dollars, as the ledger counts it


class IdeaRow(BaseModel):
    """For the lists."""

    id: int
    ticker: str
    name: str
    outcome: Outcome
    title: str  # empty: none, or it did not stand
    frame: Frame | None
    made_at: datetime


class IdeaPanel(BaseModel):
    """On a company's page: the button, how the last look went, and what came of the others."""

    ticker: str
    name: str
    why_not: str | None  # why the floor cannot look now; empty: it can
    one_run_limit: Decimal
    run: IdeaRunState | None
    ideas: list[IdeaRow]  # newest first


class IdeaLine(BaseModel):
    """One sentence. A fact has sources, or is a sentence of ours about the price. A view is what
    its writer makes of the facts."""

    kind: Kind
    text: str
    quotes: list[str]
    sources: list[PassageSource | FigureSource | AnnouncementSource]
    note: str = ""  # ours, for the owner: what to keep in mind with it. No model read it.


class IdeaPoint(BaseModel):
    facts: list[IdeaLine]
    view: str  # empty: it did not stand
    holds: Holds | None  # what the challenger says of it; empty: no answer
    answer: str  # in its words; empty: they did not stand


class TakenOut(BaseModel):
    """A sentence that did not stand. No part of the card."""

    part: Part
    kind: Kind
    text: str
    finding: ItemFinding
    why: str
    sources: list[PassageSource | FigureSource | AnnouncementSource]


class ShownTest(BaseModel):
    """A "wrong if" that code can check. The value is the floor's own judgement."""

    words: str
    by: date


class LoggedAt(BaseModel):
    value: Decimal
    currency: Currency
    day: date
    source: str


class IdeaCard(BaseModel):
    idea: IdeaRow
    ends_on: date | None
    event: IdeaLine | None
    event_on: date | None
    price: LoggedAt
    reason: list[IdeaPoint]  # of "no idea"
    case: list[IdeaPoint]
    movers: list[IdeaPoint]
    against: list[IdeaPoint]
    why: str  # of the verdict; empty: its words did not stand
    lost_a_point: bool  # a point of the case had no fact left after the check
    revised: bool
    tests: list[ShownTest]
    watch: list[str]  # the owner checks these
    unseen: list[str]
    taken_out: list[TakenOut]
    left_out: int
    withheld: int
    prompts: int
    answered_by: str
    reader: str
    analyst: str
    challenger: str
    checker: str
    cost: Decimal


def panel_of(session: Session, company: Company, settings: Settings, today: date) -> IdeaPanel:
    in_the_way = runs.busy(session, company.id)
    return IdeaPanel(
        ticker=company.ticker,
        name=company.name,
        why_not=runs.why_not(session, company, settings, today)
        or (runs.SAID_OF_BUSY["another"] if in_the_way == "another" else None),
        one_run_limit=settings.ai_one_run_usd,
        run=run_of(session, company, settings, today),
        ideas=[
            row_of(one)
            for one in session.scalars(
                select(Idea).where(Idea.company_id == company.id).order_by(Idea.id.desc())
            )
        ],
    )


def run_of(
    session: Session, company: Company, settings: Settings, today: date
) -> IdeaRunState | None:
    # The lock is let go after the run's end is written. Asked in this order, a run that ends
    # just now is never taken for one that was interrupted.
    running = runs.is_running(session, company.id)
    run = runs.last_run(session, company.id)
    if run is None:
        return None
    state: Literal["running", "done", "failed", "interrupted"]
    if run.state == "running":
        state = "running" if running else "interrupted"
    else:
        state = "done" if run.state == "done" else "failed"
    return IdeaRunState(
        state=state,
        why=runs.WORDS.get(run.problem) if run.problem else None,
        goes_on=state in ("failed", "interrupted")
        and runs.can_go_on(session, company, run, settings, today),
        doing=run.doing,
        steps_done=run.steps_done,
        steps=run.steps,
        started_at=run.started_at,
        cost=cost_of_run(session, run.id),
    )


def ideas_of(session: Session) -> list[IdeaRow]:
    """All that were ever logged, newest first, also those that were rejected."""
    return [row_of(one) for one in session.scalars(select(Idea).order_by(Idea.id.desc()))]


def row_of(idea: Idea) -> IdeaRow:
    return IdeaRow(
        id=idea.id,
        ticker=idea.company.ticker,
        name=idea.company.name,
        outcome=idea.outcome,  # type: ignore[arg-type]  # these two: checked by the database
        title=" ".join(one.text for one in idea.sentences if one.part == "title" and stands(one)),
        frame=idea.frame,  # type: ignore[arg-type]
        made_at=idea.made_at,
    )


def stands(one: IdeaSentence) -> bool:
    return one.finding is None


def card_of(session: Session, idea: Idea, settings: Settings) -> IdeaCard:
    texts = Texts(session, idea.company.ticker)

    def line(one: IdeaSentence) -> IdeaLine:
        return IdeaLine(
            kind=one.kind,  # type: ignore[arg-type]  # checked by the database
            text=one.text,
            quotes=one.quotes,
            sources=[texts.source_of(each, one.sources) for each in one.sources],
            note=old_profit(one, idea.price_day, settings.idea_old_profit_days),
        )

    standing = [one for one in idea.sentences if stands(one)]
    answers = {one.point: one for one in idea.sentences if one.part == "answers"}

    def points(part: Part) -> list[IdeaPoint]:
        found = []
        for at in dict.fromkeys(one.point for one in standing if one.part == part):
            mine = [one for one in standing if (one.part, one.point) == (part, at)]
            answer = answers.get(at) if part in ("case", "movers") else None
            found.append(
                IdeaPoint(
                    facts=[line(one) for one in mine if one.kind != "view"],
                    view=" ".join(one.text for one in mine if one.kind == "view"),
                    holds=answer.holds if answer else None,  # type: ignore[arg-type]
                    answer=answer.text if answer and stands(answer) else "",
                )
            )
        return found

    event = next((one for one in standing if one.part == "event"), None)
    return IdeaCard(
        idea=row_of(idea),
        ends_on=idea.ends_on,
        event=line(event) if event else None,
        event_on=idea.event_on,
        price=LoggedAt(
            value=idea.price,
            currency=idea.price_currency,  # type: ignore[arg-type]  # as in the prices
            day=idea.price_day,
            source=idea.price_source,
        ),
        reason=points("reason"),
        case=points("case"),
        movers=points("movers"),
        against=points("against"),
        why=" ".join(one.text for one in standing if one.part == "verdict"),
        lost_a_point={one.point for one in idea.sentences if one.part == "case"}
        != {one.point for one in standing if one.part == "case" and one.kind != "view"},
        revised=idea.revised,
        tests=[ShownTest(words=words_of(one), by=one.by) for one in idea.tests],
        watch=[one.text for one in standing if one.part == "watch"],
        unseen=idea.unseen,
        taken_out=[
            TakenOut(
                part=one.part,  # type: ignore[arg-type]  # these two: checked by the database
                kind=one.kind,  # type: ignore[arg-type]
                text=one.text,
                finding=one.finding,  # type: ignore[arg-type]  # written by `graph.py`
                why=one.why,
                sources=[texts.source_of(each, one.sources) for each in one.sources],
            )
            for one in idea.sentences
            if not stands(one) and one.text
        ],
        left_out=idea.left_out,
        withheld=idea.withheld,
        prompts=idea.prompts,
        answered_by=idea.answered_by,
        reader=idea.reader,
        analyst=idea.analyst,
        challenger=idea.challenger,
        checker=idea.checker,
        cost=cost_of_run(session, idea.run_id),
    )


def old_profit(one: IdeaSentence, price_day: date, most: int) -> str:
    """Beside the years of profit of today's price, when that profit is an old one. The past
    values, which the next sentence gives, are each of a year that had just ended."""
    if one.kind != "statement" or len(one.sources) != 1:
        return ""
    figure = one.sources[0].figure
    if figure is None or figure.measure != "profit_per_share":
        return ""
    end = figure.period_end
    if (price_day - end).days <= most:
        return ""
    return (
        f"That year ended on {end.day} {end:%B %Y}, well before this price, while a value of a "
        "past year is counted with the profit of the year that had just ended. When profit has "
        "grown since, today's number looks higher beside those than it should."
    )


def words_of(one: models.IdeaTest) -> str:
    return test_words(MadeTest.model_validate(one, from_attributes=True))


class Texts:
    """Where a passage stands in its original. Each text is looked up once."""

    def __init__(self, session: Session, ticker: str) -> None:
        self._session = session
        self._ticker = ticker
        self._reports: dict[int, tuple[ReportText, dict[int, str], Finder]] = {}
        self._documents: dict[int, tuple[Announcement, AnnouncementDocument, Finder]] = {}

    def source_of(
        self, source: models.IdeaSource, others: list[models.IdeaSource]
    ) -> PassageSource | FigureSource | AnnouncementSource:
        if source.figure:
            if source.figure.measure == "profit_per_share":
                return per_share(source.figure)
            return figure_source(source.figure, [one.figure for one in others if one.figure])
        if source.held:
            return self._of_report(source.held)
        if source.announced:
            return self._announced(source.announced)
        raise ValueError("a source that is nothing")  # the database allows no such row

    def _of_report(self, held: ReportPassage) -> PassageSource:
        if held.text_id not in self._reports:
            parts = self._session.scalars(
                select(ReportPart).where(ReportPart.text_id == held.text_id)
            )
            self._reports[held.text_id] = (
                self._session.get_one(ReportText, held.text_id),
                {part.id: part.name for part in parts},
                finder_of(self._session, held.text_id),
            )
        text, names, finder = self._reports[held.text_id]
        which: Which = "quarterly" if text.report.form.startswith("10-Q") else "annual"
        words = "" if held.kind == "table" else finder.words(held.number, held.text)
        return PassageSource(
            name=f"{LETTERS[which]}{held.number}",
            which=which,
            part=names[held.part_id],  # type: ignore[arg-type]  # checked by the database
            number=held.number,
            period_end=text.report.period_end,
            passage_kind=held.kind,  # type: ignore[arg-type]
            text=held.text,
            url=place_in(text.report.url, held.anchor, words),
        )

    def _announced(self, held: AnnouncementPassage) -> AnnouncementSource:
        if held.document_id not in self._documents:
            rows = self._session.execute(
                select(AnnouncementPassage.number, AnnouncementPassage.text)
                .where(AnnouncementPassage.document_id == held.document_id)
                .order_by(AnnouncementPassage.number)
            )
            self._documents[held.document_id] = (
                self._session.get_one(Announcement, held.announcement_id),
                self._session.get_one(AnnouncementDocument, held.document_id),
                Finder((number, text) for number, text in rows),
            )
        row, document, finder = self._documents[held.document_id]
        words = "" if held.kind == "table" else finder.words(held.number, held.text)
        return AnnouncementSource(
            name=f"{row.number} {held.number}",
            ticker=self._ticker,
            number=row.number,
            form=row.form,
            filed_on=row.filed_on,
            passage=held.number,
            passage_kind=held.kind,  # type: ignore[arg-type]
            text=held.text,
            url=place_in(document.url, held.anchor, words),
        )


def per_share(figure: Figure) -> FigureSource:
    """As its report gives it, in the shares of that time."""
    return FigureSource(
        name=f"Profit per share, {figure.label}",
        shown=f"{figure.currency} {figure.value.normalize():f}",
        calculated=None,
        start=figure.period_start,
        end=figure.period_end,
        report=ReportLink.model_validate(figure.report),
    )
