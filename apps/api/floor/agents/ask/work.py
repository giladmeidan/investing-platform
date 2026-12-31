"""Answers one question of the owner: understand, look up, write, check by code, check the facts.

A short straight line, so it is plain code and saves no steps (ADR-002): one that stopped in the
middle has cost a few cents at most, and the owner asks again. Nothing is shown of an answer before
all of its sentences were checked.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Literal, Protocol

from pydantic import BaseModel
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from floor.agents.ask.checking import (
    A_PART,
    CANNOT,
    UNUSED,
    Checked,
    beyond,
    checked,
    not_found,
    outside,
    silent,
)
from floor.agents.ask.models import AskQuestion, AskSentence, AskSource, Doing
from floor.agents.ask.prompts import (
    MOST_SEARCHES,
    VERSION,
    question_for_checker,
    question_for_reader,
    question_for_writer,
)
from floor.agents.ask.search import Material, material_for
from floor.agents.ask.shapes import Understood
from floor.agents.graph import NO_USE
from floor.agents.judging import judged
from floor.agents.prompts import CHECKER, READER, WRITER
from floor.agents.runs import Start, in_background
from floor.agents.saved import connect
from floor.agents.shapes import Judged
from floor.companies.models import (
    AnnouncementDocument,
    AnnouncementPassage,
    Company,
    ReportPassage,
    ReportText,
)
from floor.companies.text_page import Finder, finder_of, place_in
from floor.core import locks
from floor.core.settings import Settings
from floor.llm.ask import Asker, asker
from floor.llm.ledger import Run
from floor.llm.model import Question
from floor.llm.problems import AiError

log = logging.getLogger("floor.ask")

LOCK, ANY = 20_061_233, 0  # whoever answers a question holds it: one at a time
BUSY = "Another question is being answered. Ask again when it is done."
NOTHING_FOUND = "Nothing about it was found in what was searched."
UNCLEAR = "A company that could not be told from your list, so it was not looked at."

Outcome = Literal["answered", "partly", "unseen", "nothing_stood"]


class Asks(Protocol):
    """What this needs of the asker."""

    def ask[S: BaseModel](self, run: Run, question: Question[S]) -> S: ...


def asker_for(engine: Engine, settings: Settings) -> Asker:
    """With a lower limit than other runs."""
    most = min(settings.ask_one_question_usd, settings.ai_one_run_usd)
    return asker(engine, settings.model_copy(update={"ai_one_run_usd": most}))


@dataclass(frozen=True)
class Answer:
    outcome: Outcome
    unseen: list[str]
    sentences: list[Checked]
    lost: int = 0  # sentences that could not even be shown as refused


def is_running(session: Session) -> bool:
    return locks.is_held(session, LOCK, ANY)


def start(
    engine: Engine, settings: Settings, ask: Asker, asked: str, go: Start = in_background
) -> str | None:
    """The number of the question, or None while another one is being answered."""
    connection = connect(engine)
    try:
        if not locks.take(connection, LOCK, ANY):
            connection.close()
            return None
        number = uuid.uuid4().hex
        with Session(engine) as session, session.begin():
            session.add(
                AskQuestion(
                    id=number,
                    asked_at=datetime.now(UTC),
                    question=asked,
                    prompts=VERSION,
                    answered_by=ask.source,
                    reader=READER,
                    writer=WRITER,
                    checker=CHECKER,
                    state="running",
                    doing="understanding",
                    steps_done=0,
                    advice=False,
                    searched=[],
                    unseen=[],
                    withheld=0,
                )
            )
    except BaseException:
        connection.close()
        raise

    def run() -> None:
        # The lock goes with the connection, whatever happens.
        try:
            go_through(engine, settings, ask, number)
        finally:
            connection.close()

    go(run)
    return number


def go_through(engine: Engine, settings: Settings, ask: Asks, number: str) -> None:
    try:
        Answering(engine, settings, ask, number).work()
        return
    except AiError as error:
        problem: str = error.problem
    except Exception:
        log.exception("a question was not answered", extra={"fields": {"run": number}})
        problem = "fault"
    with Session(engine) as session, session.begin():
        row = session.get_one(AskQuestion, number)
        row.state, row.problem, row.ended_at = "failed", problem, datetime.now(UTC)


class Answering:
    """The steps for one question."""

    def __init__(self, engine: Engine, settings: Settings, ask: Asks, number: str) -> None:
        self._engine, self._settings, self._ask = engine, settings, ask
        self._number, self._run = number, Run("run", number)

    def work(self) -> None:
        with Session(self._engine) as session:
            row = session.get_one(AskQuestion, self._number)
            asked, today = row.question, row.asked_at.astimezone(UTC).date()
            listed = session.scalars(
                select(Company).where(Company.hidden_at.is_(None)).order_by(Company.position)
            ).all()
            session.expunge_all()
        understood = self._ask.ask(self._run, question_for_reader(asked, listed))
        understood, companies, unseen = sorted_out(understood, asked, listed)
        material = Material({})
        if companies:
            with Session(self._engine) as session:
                material = material_for(session, companies, understood, self._settings, today)
        with Session(self._engine) as session, session.begin():
            row = session.get_one(AskQuestion, self._number)
            row.advice = understood.advice
            row.searched, row.withheld = material.searched, material.withheld
            row.doing, row.steps_done = "answering", 1
        self._store(
            answer_from(
                *(self._ask, self._run, asked, understood, material, unseen, today),
                most=self._settings.ask_sentences,
                note=self._note,
            ),
            material,
            [*companies],
        )

    def _note(self, doing: Doing, done: int, steps: int) -> None:
        """For the screen: how far it is."""
        with Session(self._engine) as session, session.begin():
            row = session.get_one(AskQuestion, self._number)
            row.doing, row.steps_done, row.steps = doing, done, steps

    def _store(self, answer: Answer, material: Material, companies: list[Company]) -> None:
        numbers = {one.ticker: one.id for one in companies}
        with Session(self._engine) as session, session.begin():
            row = session.get_one(AskQuestion, self._number)
            links = Links(session, material)
            for at, one in enumerate(answer.sentences, start=1):
                sources = [links.source(name) for name in one.passages]
                sources += [AskSource(figure_id=figure) for figure in one.figures]
                for place, source in enumerate(sources, start=1):
                    source.position = place
                stands = one.finding is None
                if stands and not sources:
                    raise ValueError("a sentence without a source")
                row.sentences.append(
                    AskSentence(
                        position=at,
                        company_id=numbers[one.company],
                        side=one.side,
                        text=one.text,
                        quotes=one.quotes,
                        finding=one.finding,
                        why="" if stands else one.why,
                        sources=sources,
                    )
                )
            row.outcome, row.unseen = answer.outcome, answer.unseen
            row.state, row.ended_at = "done", datetime.now(UTC)


def sorted_out(
    said: Understood, asked: str, listed: Sequence[Company]
) -> tuple[Understood, list[Company], list[str]]:
    """What the model said, held against the list: what to look for, in which companies, and what
    the floor cannot see at all. Without anything to look for there are no companies."""
    named = {one.casefold() for one in said.companies}
    mine = [one for one in listed if named & {one.ticker.casefold(), one.name.casefold()}]
    unseen = outside(said.outside, asked) + beyond(said.beyond)
    if named - {name.casefold() for one in listed for name in (one.ticker, one.name)}:
        unseen.append(UNCLEAR)
    unseen += [
        f"{one.name}. It files no reports with the SEC, so only its prices and news are in the app."
        for one in mine
        if one.reports == "none"
    ]
    searches = [one for one in dict.fromkeys(said.searches) if one.isprintable() and one]
    said = said.model_copy(update={"searches": searches[:MOST_SEARCHES]})
    companies = [one for one in mine if one.reports != "none"]
    if not (said.searches or said.figures or said.latest or said.advice):
        companies = []
    if not companies and not unseen:
        unseen = [CANNOT["other"]]
    return said, companies, unseen


def answer_from(
    ask: Asks,
    run: Run,
    asked: str,
    understood: Understood,
    material: Material,
    unseen: Sequence[str],
    today: date,
    most: int,
    note: Callable[[Doing, int, int], None] = lambda doing, done, steps: None,
) -> Answer:
    """The writer and the two checks. The evaluation goes through this too."""
    unseen = [*unseen, *material.empty]
    # "What is new" is never a whole answer when only the start of some announcements was read.
    starts = [f"{one[:1].upper()}{one[1:]}" for one in material.starts]
    unread = [*starts, *(f"{one}." for one in material.unread)]
    if not material.passages and not material.figures:
        # Nothing to answer from, so nothing more is paid for.
        nothing = [NOTHING_FOUND, *unread] if material.names else []
        return Answer("unseen", [*unseen, *nothing], [])
    advice = understood.advice
    said = ask.ask(run, question_for_writer(asked, material, advice, today))
    if not advice:
        missing = not_found(said.not_found, asked)
        unseen += missing or ([A_PART] if said.extent == "part" else [])
    if said.extent == "nothing" or not said.sentences:
        return Answer("unseen", [*(unseen or [NOTHING_FOUND]), *unread], [])
    sentences, lost = checked(said.sentences, material, advice, most)
    unseen += [*silent(sentences, material), *([UNUSED] if lost else [])]
    # One without a passage holds only our own figures and words that code knows.
    waiting = [one for one in sentences if one.finding is None and one.passages]
    for at, one in enumerate(waiting):
        note("checking", 2 + at, 2 + len(waiting))
        found = judge(ask, run, one, material)
        one.quotes = found.quotes
        if found.finding != "supported":
            one.finding, one.why = found.finding, found.why
    if all(one.finding for one in sentences):
        return Answer("nothing_stood", [*unseen, *unread], sentences, lost)
    is_whole = (
        said.extent == "all"
        and not (unseen or starts)
        and not any(one.finding for one in sentences)
    )
    unseen += unread if not is_whole else []
    return Answer("answered" if is_whole or advice else "partly", unseen, sentences, lost)


def judge(ask: Asks, run: Run, one: Checked, material: Material) -> Judged:
    company = material.names[one.company]
    question = question_for_checker(company, one.text, one.written, one.passages, material)
    try:
        verdict = ask.ask(run, question)
    except AiError as error:
        if error.problem not in NO_USE:
            raise
        return Judged(finding="no_answer", why="", quotes=[])
    return judged(verdict, [material.passages[name].place for name in one.passages])


class Links:
    """Where the original of a passage opens. A stored passage never changes, nor does this."""

    def __init__(self, session: Session, material: Material) -> None:
        self._session, self._material = session, material
        self._finders: dict[tuple[str, int], Finder] = {}

    def source(self, name: str) -> AskSource:
        which, number, passage = self._material.passages[name].key
        if which == "report":
            held = self._session.get_one(ReportPassage, (number, passage))
            text = self._session.get_one(ReportText, number)
            if (which, number) not in self._finders:
                self._finders[which, number] = finder_of(self._session, number)
            url = self._place(text.report.url, held, self._finders[which, number])
            return AskSource(text_id=number, passage=passage, url=url)
        told = self._session.get_one(AnnouncementPassage, (number, passage))
        page = self._session.get_one(AnnouncementDocument, told.document_id)
        if (which, page.id) not in self._finders:
            rows = self._session.execute(
                select(AnnouncementPassage.number, AnnouncementPassage.text)
                .where(AnnouncementPassage.document_id == page.id)
                .order_by(AnnouncementPassage.number)
            )
            self._finders[which, page.id] = Finder((at, text) for at, text in rows)
        url = self._place(page.url, told, self._finders[which, page.id])
        return AskSource(announcement_id=number, announced=passage, url=url)

    @staticmethod
    def _place(url: str, row: ReportPassage | AnnouncementPassage, finder: Finder) -> str:
        words = "" if row.kind == "table" else finder.words(row.number, row.text)
        return place_in(url, row.anchor, words)
