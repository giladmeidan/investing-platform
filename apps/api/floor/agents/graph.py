"""A company file: read, write, check by code, check the facts, correct once, store.

Each step is saved before the next begins. One question to a model is one step, so no answer that
was saved is asked for, or paid for, again. What the fact checker does not let stand goes back to
the analyst once. No path leads there twice.
The order of the steps is plain code. The models have no tools and choose nothing.
"""

from __future__ import annotations

import logging
import operator
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Annotated, Any, Literal, TypedDict

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from floor.agents.checks import problem_with
from floor.agents.judging import (
    again,
    checked,
    id_of,
    judged,
    refused,
    second_tries,
    settled,
    to_judge,
)
from floor.agents.material import Given, Plan, passages_of, plan_of
from floor.agents.models import (
    CompanyFile,
    Doing,
    FileFinding,
    FileRun,
    FileSentence,
    FileSource,
    FileText,
    FindingSource,
)
from floor.agents.prompts import (
    CHECKER,
    READER,
    VERSION,
    WRITER,
    question_for_checker,
    question_for_corrector,
    question_for_reader,
    question_for_writer,
)
from floor.agents.shapes import SECTIONS, Checked, Fact, Judged, Kept, Refused, Second, Written
from floor.companies.models import Company
from floor.core.settings import Settings
from floor.llm.ask import Asker
from floor.llm.ledger import Run
from floor.llm.problems import AiError

log = logging.getLogger("floor.agents")
MOST_STEPS = 500  # far more than the longest report has questions; only a mistake gets there
# The model answered, and the answer is of no use. About one sentence that is no reason to stop:
# the sentence counts as not supported.
NO_USE = ("refusal", "cut_off", "wrong_shape")


class State(TypedDict, total=False):
    """Plain values only, because it is stored."""

    plan: dict[str, Any]
    read: int  # pieces done
    facts: Annotated[list[dict[str, Any]], operator.add]
    written: dict[str, Any]
    sentences: list[dict[str, Any]]
    left_out: int
    judged: Annotated[list[dict[str, Any]], operator.add]  # the fact checker's answers
    tries: list[dict[str, Any]]  # what the analyst made of what did not stand
    judged_again: Annotated[list[dict[str, Any]], operator.add]


class NothingLeft(Exception):
    """No fact or no sentence passed the check, so there is no file."""


class PartEmpty(Exception):
    """A part that the analyst wrote has nothing left, so there is no file."""


class Analyst:
    """The steps of one run."""

    def __init__(
        self, engine: Engine, settings: Settings, asker: Asker, run: Run, company_id: int
    ) -> None:
        self._engine, self._settings = engine, settings
        self._asker, self._run, self._company_id = asker, run, company_id
        self._given: dict[str, Given] | None = None

    def plan(self, state: State) -> State:
        with Session(self._engine) as session:
            company = session.get_one(Company, self._company_id)
            plan = plan_of(session, company, self._settings)
        self._note("reading", 0, len(plan.pieces) + 1)
        return {"plan": plan.model_dump(mode="json"), "read": 0}

    def read(self, state: State) -> State:
        """One piece of a report. Facts that do not fit their passages go no further."""
        plan, at = Plan.model_validate(state["plan"]), state["read"]
        given = self._passages(state)
        piece = plan.pieces[at]
        answer = self._asker.ask(self._run, question_for_reader(plan, piece, given))
        shown = {
            name: given[name].place for one in piece.numbers if (name := f"{piece.letter}{one}")
        }
        kept, problems = [], Counter[str]()
        for fact in answer.facts:
            if problem := problem_with(fact.text, fact.passages, shown, {}):
                problems[problem] += 1
            else:
                kept.append(fact.model_dump())
        self._say("facts checked", kept=len(kept), left_out=dict(problems))
        self._note("writing" if at + 1 == len(plan.pieces) else "reading", at + 1)
        return {"read": at + 1, "facts": kept}

    def write(self, state: State) -> State:
        plan = Plan.model_validate(state["plan"])
        facts = [Fact.model_validate(one) for one in state.get("facts", [])]
        if not facts:
            raise NothingLeft
        answer = self._asker.ask(self._run, question_for_writer(plan, facts))
        self._note("checking", len(plan.pieces) + 1)
        return {"written": answer.model_dump()}

    def check(self, state: State) -> State:
        plan = Plan.model_validate(state["plan"])
        facts = [Fact.model_validate(one) for one in state["facts"]]
        written = Written.model_validate(state["written"])
        sentences, problems = checked(written, plan, facts, self._passages(state))
        to_correct = sum(one.refused_as is not None for one in sentences)
        self._say(
            "sentences checked",
            kept=len(sentences),
            of_which_to_correct=to_correct,
            left_out=dict(problems),
        )
        if not sentences:
            raise NothingLeft
        # Before the fact checker costs anything.
        left = {one.written for one in sentences}  # one that stands in another part counts too
        parts = [getattr(written, section) for section in SECTIONS]
        if any(part and not any(one.text in left for one in part) for part in parts):
            raise PartEmpty
        done = len(plan.pieces) + 1
        self._note("checking", done, done + len(to_judge(sentences)))
        return {
            "sentences": [one.model_dump() for one in sentences],
            "left_out": problems.total(),
        }

    def judge(self, state: State) -> State:
        """The fact checker reads one sentence and its passages, and nothing else."""
        sentences, before = sentences_in(state), state.get("judged", [])
        at = to_judge(sentences)[len(before)]
        answer = self._judged(state, sentences[at])
        self._note("checking", len(state["plan"]["pieces"]) + 2 + len(before))
        return {"judged": [answer.model_dump()]}

    def correct(self, state: State) -> State:
        """The one new try: what did not stand goes back to the analyst."""
        plan, given = Plan.model_validate(state["plan"]), self._passages(state)
        sentences = sentences_in(state)
        rejected = refused(sentences, judgements(state, "judged"))
        done = len(plan.pieces) + 1 + len(state["judged"])
        self._note("correcting", done, done + 1)
        asks = [(id_of(at), sentences[at], found) for at, found in rejected]
        try:
            answer = self._asker.ask(self._run, question_for_corrector(plan, asks, given))
        except AiError as error:
            if error.problem not in NO_USE:
                raise
            answer = None
        tries = second_tries(answer, sentences, rejected, plan, given)
        self._say("sentences corrected", rejected=len(rejected), again=len(again(tries)))
        self._note("checking", done + 1, done + 1 + len(again(tries)))
        return {"tries": [one.model_dump() for one in tries]}

    def judge_again(self, state: State) -> State:
        """The same checker, once, for a corrected sentence."""
        before = state.get("judged_again", [])
        answer = self._judged(state, again(tries_in(state))[len(before)])
        done = len(state["plan"]["pieces"]) + 2 + len(state["judged"])
        self._note("checking", done + 1 + len(before))
        return {"judged_again": [answer.model_dump()]}

    def _judged(self, state: State, sentence: Checked) -> Judged:
        plan, given = Plan.model_validate(state["plan"]), self._passages(state)
        try:
            verdict = self._asker.ask(self._run, question_for_checker(plan, sentence, given))
        except AiError as error:
            if error.problem not in NO_USE:
                raise
            return Judged(finding="no_answer", why="", quotes=[])
        return judged(verdict, [given[name].place for name in sentence.passages])

    def store(self, state: State) -> State:
        """All of the file or nothing. It takes the place of the last one only now."""
        plan, sentences = Plan.model_validate(state["plan"]), sentences_in(state)
        # It fails when an answer of the fact checker is missing.
        kept, out = settled(
            *(sentences, judgements(state, "judged")),
            *(tries_in(state), judgements(state, "judged_again")),
        )
        self._say("facts checked", kept=len(kept), refused=len(out))
        lost = {one.section for one in sentences} - {one.sentence.section for one in kept}
        if lost - {one.sentence.section for one in out if one.second == "double"}:
            raise PartEmpty
        with Session(self._engine) as session, session.begin():
            run = session.get_one(FileRun, self._run.id, with_for_update=True)
            # The app can stop after this was stored and before the run noted it.
            already = session.scalar(select(CompanyFile.id).where(CompanyFile.run_id == run.id))
            if already is None:
                file = self._file(plan, kept, state["left_out"])
                session.add(file)
                session.flush()  # a finding points at the sentence that took its place
                file.findings = [finding_row(at, one) for at, one in enumerate(out, start=1)]
            run.state, run.problem, run.ended_at = "done", None, datetime.now(UTC)
        return {}

    def _file(self, plan: Plan, kept: list[Kept], left_out: int) -> CompanyFile:
        file = CompanyFile(
            company_id=self._company_id,
            run_id=self._run.id,
            made_at=datetime.now(UTC),
            prompts=VERSION,
            answered_by=self._asker.source,
            reader=READER,
            writer=WRITER,
            checker=CHECKER,
            left_out=left_out,
            withheld=plan.withheld,
        )
        file.texts = [FileText(text_id=one.text_id) for one in plan.texts]
        for at, one in enumerate(kept, start=1):
            sentence = one.sentence
            if not sentence.sources:
                raise ValueError("a sentence without a source")
            row = FileSentence(
                position=at, section=sentence.section, text=sentence.text, quotes=one.quotes
            )
            row.sources = [
                FileSource(position=place, **source.model_dump())
                for place, source in enumerate(sentence.sources, start=1)
            ]
            file.sentences.append(row)
        return file

    def _passages(self, state: State) -> dict[str, Given]:
        if self._given is None:
            with Session(self._engine) as session:
                self._given = passages_of(session, Plan.model_validate(state["plan"]).texts)
        return self._given

    def _note(self, doing: Doing, done: int, steps: int | None = None) -> None:
        """For the screen: how far it is."""
        with Session(self._engine) as session, session.begin():
            run = session.get_one(FileRun, self._run.id)
            run.doing, run.steps_done, run.steps = doing, done, steps or run.steps

    def _say(self, message: str, **fields: Any) -> None:
        log.info(message, extra={"fields": {"run": self._run.id, **fields}})


def finding_row(at: int, one: Refused) -> FileFinding:
    row = FileFinding(
        position=at,
        section=one.sentence.section,
        text=one.sentence.text,
        finding=one.first.finding,
        why=one.first.why,
        quotes=one.first.quotes,
        rewritten=one.rewritten,
        second=one.second,
        second_why=one.second_why,
        sentence=one.kept_as,
    )
    passages = [source for source in one.sentence.sources if source.passage is not None]
    row.sources = [
        FindingSource(position=place, text_id=source.text_id, passage=source.passage)
        for place, source in enumerate(passages, start=1)
    ]
    return row


def sentences_in(state: State) -> list[Checked]:
    return [Checked.model_validate(one) for one in state["sentences"]]


def tries_in(state: State) -> list[Second]:
    return [Second.model_validate(one) for one in state.get("tries", [])]


def judgements(state: State, which: Literal["judged", "judged_again"]) -> list[Judged]:
    answers: Sequence[dict[str, Any]] = state.get(which, [])
    return [Judged.model_validate(one) for one in answers]


def next_step(state: State) -> Literal["read", "write"]:
    return "read" if state["read"] < len(state["plan"]["pieces"]) else "write"


def after_check(state: State) -> Literal["judge", "correct", "judge_again", "store"]:
    sentences, first = sentences_in(state), judgements(state, "judged")
    if len(first) < len(to_judge(sentences)):
        return "judge"
    if "tries" not in state:
        return "correct" if refused(sentences, first) else "store"
    left = len(again(tries_in(state))) - len(state.get("judged_again", []))
    return "judge_again" if left > 0 else "store"


def work(analyst: Analyst, saver: PostgresSaver, run_id: str) -> None:
    """Runs all steps, or those that are left when the run was begun before."""
    graph = StateGraph(State)
    graph.add_node("plan", analyst.plan)
    graph.add_node("read", analyst.read)
    graph.add_node("write", analyst.write)
    graph.add_node("check", analyst.check)
    graph.add_node("judge", analyst.judge)
    graph.add_node("correct", analyst.correct)
    graph.add_node("judge_again", analyst.judge_again)
    graph.add_node("store", analyst.store)
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", next_step)
    graph.add_conditional_edges("read", next_step)
    graph.add_edge("write", "check")
    for step in ("check", "judge", "correct", "judge_again"):
        graph.add_conditional_edges(step, after_check)
    graph.add_edge("store", END)
    whole = graph.compile(checkpointer=saver)
    config: Any = {"configurable": {"thread_id": run_id}, "recursion_limit": MOST_STEPS}
    # LangGraph can send every step to an outside service when a variable of the computer says so.
    with tracing_context(enabled=False):
        begun = whole.get_state(config).created_at is not None
        # sync: a step is stored before the next one, which may cost money, begins.
        whole.invoke(None if begun else {}, config, durability="sync")
