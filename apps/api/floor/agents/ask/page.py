"""What the Ask screen shows, from what is stored."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from floor.agents.ask.models import AskQuestion, AskSentence, Doing
from floor.agents.ask.shapes import Side
from floor.agents.ask.work import Outcome, is_running
from floor.agents.file_page import FigureSource, PassageSource, figure_source
from floor.agents.material import LETTERS
from floor.agents.runs import WORDS
from floor.agents.shapes import Finding
from floor.companies.models import Announcement, Figure, ReportPart, ReportText
from floor.companies.text_reading import Which
from floor.core.settings import Settings
from floor.llm.ask import off_because
from floor.llm.ledger import cost_of_run
from floor.llm.problems import SAID
from floor.sources.company_reports import PassageKind
from floor.sources.report_parts import family_of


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


class AnswerSentence(BaseModel):
    text: str
    side: Side
    checked_by: Literal["fact checker", "code"]  # code: it holds only our own figures
    quotes: list[str]
    sources: list[PassageSource | AnnouncementSource | FigureSource]


class RefusedSentence(BaseModel):
    """It did not stand, and is no part of the answer."""

    text: str
    company: str
    finding: Finding
    why: str
    quotes: list[str]
    sources: list[PassageSource | AnnouncementSource | FigureSource]


class AboutCompany(BaseModel):
    ticker: str
    name: str
    sentences: list[AnswerSentence]


class ShownQuestion(BaseModel):
    id: str
    question: str
    asked_at: datetime
    ended_at: datetime | None
    # `interrupted`: the app stopped in the middle of it. It does not go on.
    state: Literal["running", "done", "failed", "interrupted"]
    why: str | None  # what went wrong, in words
    doing: Doing
    steps_done: int
    steps: int | None
    outcome: Outcome | None
    advice: bool  # it asked what to do with a share, so it gets both sides and no advice
    answer: list[AboutCompany]
    unseen: list[str]
    refused: list[RefusedSentence]
    searched: list[str]
    withheld: int
    cost: Decimal
    prompts: int
    answered_by: str
    reader: str
    writer: str
    checker: str
    hidden: bool


class AskPage(BaseModel):
    why_not: str | None  # why nothing can be asked now; empty: it can
    highest: Decimal  # what one question can cost at most
    question_characters: int
    running: bool
    questions: list[ShownQuestion]  # newest first
    hidden: int  # how many are hidden
    more: int  # older ones that are not in `questions`


def ask_page_of(session: Session, settings: Settings, hidden: bool) -> AskPage:
    # The lock is let go after the end is written. Asked in this order, a question that ends just
    # now is never taken for one that was interrupted.
    running = is_running(session)
    # One is answered at a time, so only the newest can be running.
    newest = select(AskQuestion.id).order_by(AskQuestion.asked_at.desc()).limit(1)
    now = session.scalar(newest) if running else None
    which = AskQuestion.hidden_at.is_not(None) if hidden else AskQuestion.hidden_at.is_(None)
    rows = session.scalars(
        select(AskQuestion)
        .where(which)
        .order_by(AskQuestion.asked_at.desc(), AskQuestion.id)
        .limit(settings.ask_shown)
    ).all()
    counts = {
        is_hidden: count
        for is_hidden, count in session.execute(
            select(AskQuestion.hidden_at.is_not(None), func.count()).group_by(
                AskQuestion.hidden_at.is_not(None)
            )
        )
    }
    return AskPage(
        why_not=why_not(session, settings),
        highest=min(settings.ask_one_question_usd, settings.ai_one_run_usd),
        question_characters=settings.ask_question_characters,
        running=running,
        questions=[shown(session, row, row.id == now) for row in rows],
        hidden=counts.get(True, 0),
        more=counts.get(hidden, 0) - len(rows),
    )


def why_not(session: Session, settings: Settings) -> str | None:
    if problem := off_because(settings):
        return SAID[problem]
    if session.scalar(select(ReportText.id).limit(1)) is None:
        if session.scalar(select(Figure.id).limit(1)) is None:
            return "No report was read yet, so there is nothing to look in. Refresh a company."
    return None


def shown(session: Session, row: AskQuestion, running: bool) -> ShownQuestion:
    state: Literal["running", "done", "failed", "interrupted"]
    if row.state == "running":
        state = "running" if running else "interrupted"
    else:
        state = "done" if row.state == "done" else "failed"
    about: dict[str, AboutCompany] = {}
    refused = []
    for one in row.sentences:
        sources = sources_of(session, one)
        if one.finding:
            refused.append(
                RefusedSentence(
                    text=one.text,
                    company=one.company.name,
                    finding=one.finding,  # type: ignore[arg-type]  # checked by the database
                    why=one.why,
                    quotes=one.quotes,
                    sources=sources,
                )
            )
            continue
        company = one.company
        mine = about.setdefault(
            company.ticker, AboutCompany(ticker=company.ticker, name=company.name, sentences=[])
        )
        mine.sentences.append(
            AnswerSentence(
                text=one.text,
                side=one.side,  # type: ignore[arg-type]
                checked_by="code" if all(s.kind == "figure" for s in sources) else "fact checker",
                quotes=one.quotes,
                sources=sources,
            )
        )
    return ShownQuestion(
        id=row.id,
        question=row.question,
        asked_at=row.asked_at,
        ended_at=row.ended_at,
        state=state,
        why=WORDS.get(row.problem) if row.problem else None,
        doing=row.doing,
        steps_done=row.steps_done,
        steps=row.steps,
        outcome=row.outcome,  # type: ignore[arg-type]
        advice=row.advice,
        answer=list(about.values()),
        unseen=row.unseen,
        refused=refused,
        searched=row.searched,
        withheld=row.withheld,
        cost=cost_of_run(session, row.id),
        prompts=row.prompts,
        answered_by=row.answered_by,
        reader=row.reader,
        writer=row.writer,
        checker=row.checker,
        hidden=row.hidden_at is not None,
    )


def sources_of(
    session: Session, sentence: AskSentence
) -> list[PassageSource | AnnouncementSource | FigureSource]:
    figures = [one.figure for one in sentence.sources if one.figure]
    found: list[PassageSource | AnnouncementSource | FigureSource] = []
    for one in sentence.sources:
        if one.held:
            part = session.get_one(ReportPart, one.held.part_id)
            report = session.get_one(ReportText, one.held.text_id).report
            which: Which = "quarterly" if family_of(report.form) == "10-Q" else "annual"
            found.append(
                PassageSource(
                    name=f"{LETTERS[which]}{one.held.number}",
                    which=which,
                    part=part.name,  # type: ignore[arg-type]  # checked by the database
                    number=one.held.number,
                    period_end=report.period_end,
                    passage_kind=one.held.kind,  # type: ignore[arg-type]
                    text=one.held.text,
                    url=one.url or "",
                )
            )
        elif one.told:
            announcement = session.get_one(Announcement, one.told.announcement_id)
            found.append(
                AnnouncementSource(
                    name=f"{announcement.number} {one.told.number}",
                    ticker=sentence.company.ticker,
                    number=announcement.number,
                    form=announcement.form,
                    filed_on=announcement.filed_on,
                    passage=one.told.number,
                    passage_kind=one.told.kind,  # type: ignore[arg-type]
                    text=one.told.text,
                    url=one.url or "",
                )
            )
        elif one.figure:
            found.append(figure_source(one.figure, figures))
    return found
