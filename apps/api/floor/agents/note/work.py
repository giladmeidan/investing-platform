"""Makes the daily note: code puts the list together, and the editor writes on top of it only when
something was announced or filed.

The list is stored before any model is asked, so it is there whatever happens to the sentences.
Plain code, as for a question to the floor: one note costs a few cents at most. One that was
stopped in the middle asks again, and all its calls share one limit (`note_usd`).
"""

from __future__ import annotations

import logging
from collections.abc import Collection
from datetime import date, datetime
from typing import Protocol

from pydantic import BaseModel
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from floor.agents.checks import HANDLE
from floor.agents.graph import NO_USE
from floor.agents.judging import judged, stands_in
from floor.agents.note.checking import Checked, checked, openings_of
from floor.agents.note.facts import NoNote, make
from floor.agents.note.material import Material, material_for
from floor.agents.note.models import DailyNote, NoteSentence, NoteSource
from floor.agents.note.prompts import (
    VERSION,
    question_for_checker,
    question_for_editor,
    question_for_second_try,
)
from floor.agents.note.shapes import Said, SaidAgain
from floor.agents.numbers import ORDER
from floor.agents.prompts import CHECKER, WRITER
from floor.agents.shapes import Judged
from floor.companies import store
from floor.companies.models import AnnouncementDocument, AnnouncementPassage
from floor.companies.text_page import Finder, place_in
from floor.core.settings import Settings
from floor.llm.ask import Asker, asker, off_because
from floor.llm.ledger import Run
from floor.llm.model import Question
from floor.llm.problems import AiError

log = logging.getLogger("floor.note")

STOPPED = "stopped"  # the app stopped in the middle of it, and no run goes on with it


class Asks(Protocol):
    """What this needs of the asker."""

    def ask[S: BaseModel](self, run: Run, question: Question[S]) -> S: ...


def editor(engine: Engine, settings: Settings) -> Asker | None:
    """With a lower limit than other runs. None when AI is off."""
    if off_because(settings):
        return None
    most = min(settings.note_usd, settings.ai_one_run_usd)
    return asker(engine, settings.model_copy(update={"ai_one_run_usd": most}))


def give_up(session: Session) -> None:
    """No run goes on with a note that was stopped in the middle: a newer one took over, or the
    owner turned the automatic runs off."""
    for old in session.scalars(select(DailyNote).where(DailyNote.state == "writing")):
        old.state, old.problem = "failed", STOPPED


def begin(
    session: Session, settings: Settings, before: date, now: datetime, read: Collection[int]
) -> DailyNote | NoNote:
    """Stores the list. `writing`: something in it is for the editor. `read`: see `make`."""
    give_up(session)
    note = make(session, settings, before, now, read)
    if isinstance(note, DailyNote) and note.events:
        material = material_for(session, note, list(store.shown(session)), settings)
        note.withheld, note.cut = material.withheld, material.cut
        note.state = "quiet" if material.is_empty else "writing"
    return note


def write(engine: Engine, settings: Settings, ask: Asker | None, number: int) -> None:
    """The editor's part. Whatever goes wrong, the note keeps its list and says why it has no
    sentences."""
    problem: str | None = None
    try:
        with Session(engine) as session:
            note = session.get_one(DailyNote, number)
            run = Run("run", note.run_id)
            material = material_for(session, note, list(store.shown(session)), settings)
        if ask is None:
            problem = off_because(settings) or "no_key"
        else:
            sentences = sentences_from(ask, run, material, settings.note_sentences)
            with Session(engine) as session, session.begin():
                keep(session, number, sentences, material, ask.source)
    except AiError as error:
        problem = error.problem
    except Exception:
        log.exception("the note has no sentences", extra={"fields": {"note": number}})
        problem = "fault"
    if problem:
        with Session(engine) as session, session.begin():
            note = session.get_one(DailyNote, number)
            note.state, note.problem = "failed", problem


def sentences_from(ask: Asks, run: Run, material: Material, most: int) -> list[Checked]:
    """The editor and the two checks. The evaluation goes through this too. What code does not let
    stand for a number goes back to the editor once. What does not stand then is taken out."""
    sentences = checked(ask.ask(run, question_for_editor(material)).sentences, material, most)
    for one in sentences:
        # One without a passage holds only our own figures and words that code knows.
        if one.finding is None and one.passages:
            found = judge(ask, run, one, material)
            one.quotes = found.quotes
            if found.finding != "supported":
                one.finding, one.why = found.finding, found.why
    try:
        try_again(ask, run, sentences, material)
    except AiError as error:  # what stands already is worth more than a second try
        log.warning("no second try", extra={"fields": {"problem": error.problem}})
    return sentences


def try_again(ask: Asks, run: Run, sentences: list[Checked], material: Material) -> None:
    """Puts a new sentence in the place of one that code refused for a number, when it passes the
    same two checks. Nothing else is tried again: who rewords advice only hides it."""
    rejected = {
        f"S{at}": (one, may_use(one, material))
        for at, one in enumerate(sentences, start=1)
        if one.problem in ORDER and one.passages
    }
    if not rejected:
        return
    answer = ask.ask(run, question_for_second_try(rejected, material))
    new = {one.id: one for one in reversed(answer.sentences) if one.text}
    for at, old in enumerate(sentences):
        name = f"S{at + 1}"
        if name not in rejected or name not in new:
            continue
        one = second_of(old, new[name], rejected[name][1], material)
        standing = {other.text for other in sentences if other.finding is None}
        if one is None or one.text in standing:
            continue
        found = judge(ask, run, one, material)
        if found.finding == "supported":
            one.quotes, one.first = found.quotes, old.text
            sentences[at] = one


def may_use(one: Checked, material: Material) -> list[str]:
    """Its own passages, and the opening lines of their pages, which name the quarter."""
    return list(dict.fromkeys([*one.passages, *openings_of(one.passages, material)]))


def second_of(
    old: Checked, said: SaidAgain, allowed: Collection[str], material: Material
) -> Checked | None:
    """The new sentence, when code lets it stand. What the editor was not shown with it is a
    guess."""
    handles = set(HANDLE.findall(said.text)) - set(HANDLE.findall(old.written))
    if handles or not said.passages or not set(said.passages) <= set(allowed):
        return None
    one = Said(company=old.company, text=said.text, passages=said.passages)
    found = checked([one], material, 1)
    return found[0] if found and found[0].finding is None else None


def judge(ask: Asks, run: Run, one: Checked, material: Material) -> Judged:
    """A "supported" with a quote that stands nowhere says nothing of the sentence. Then the fact
    checker is asked once more, and that answer counts, whatever it is."""
    places = [material.passages[name].place for name in one.passages]
    misquoted: list[str] = []
    for last in (False, True):
        question = question_for_checker(
            *(material.names[one.company], one.text, one.written, one.passages, material),
            misquoted,
        )
        try:
            verdict = ask.ask(run, question)
        except AiError as error:
            if error.problem not in NO_USE:
                raise
            return Judged(finding="no_answer", why="", quotes=[])
        found = judged(verdict, places)
        misquoted = [
            quote
            for quote in verdict.quotes
            if not any(stands_in(quote, f"{place.text}\n{place.before}") for place in places)
        ]
        if last or found.finding != "no_quote" or not misquoted:
            break
    return found


def keep(
    session: Session, number: int, sentences: list[Checked], material: Material, source: str
) -> None:
    note = session.get_one(DailyNote, number)
    ids = {event.company.ticker: event.company_id for event in note.events}
    for at, one in enumerate(sentences, start=1):
        if one.company not in ids:
            note.left_out += 1  # code refused it already, and nobody can say whose it is
            continue
        sources = [source_of(session, material, name) for name in one.passages]
        sources += [NoteSource(figure_id=figure) for figure in one.figures]
        for place, held in enumerate(sources, start=1):
            held.position = place
        if one.finding is None and not sources:
            raise ValueError("a sentence without a source")
        note.sentences.append(
            NoteSentence(
                position=at,
                company_id=ids[one.company],
                text=one.text,
                quotes=one.quotes,
                finding=one.finding,
                why=one.why if one.finding else "",
                sources=sources,
            )
        )
    note.state, note.prompts, note.answered_by = "written", VERSION, source
    note.writer, note.checker = WRITER, CHECKER


def source_of(session: Session, material: Material, name: str) -> NoteSource:
    """With the place where the original opens. A stored passage never changes, nor does this."""
    found = material.passages[name]
    held = session.get_one(AnnouncementPassage, (found.announcement_id, found.number))
    page = session.get_one(AnnouncementDocument, held.document_id)
    rows = session.execute(
        select(AnnouncementPassage.number, AnnouncementPassage.text)
        .where(AnnouncementPassage.document_id == page.id)
        .order_by(AnnouncementPassage.number)
    )
    finder = Finder((at, text) for at, text in rows)
    words = "" if held.kind == "table" else finder.words(held.number, held.text)
    return NoteSource(
        announcement_id=found.announcement_id,
        passage=found.number,
        url=place_in(page.url, held.anchor, words),
    )
