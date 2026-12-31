"""The analyst: read, write, check by code, store. Each step is saved before the next begins.

One question to a model is one step, so no answer that was saved is asked for, or paid for, again.
The order of the steps is plain code. The models have no tools and choose nothing.
"""

from __future__ import annotations

import logging
import operator
from collections import Counter
from datetime import UTC, datetime
from typing import Annotated, Any, Literal, TypedDict

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from floor.agents.checks import HANDLE, filled, problem_with
from floor.agents.material import Given, Plan, passages_of, plan_of
from floor.agents.models import CompanyFile, FileRun, FileSentence, FileSource, FileText
from floor.agents.prompts import READER, VERSION, WRITER, question_for_reader, question_for_writer
from floor.agents.shapes import SECTIONS, Checked, Fact, Source, Written
from floor.companies.models import Company
from floor.core.settings import Settings
from floor.llm.ask import Asker
from floor.llm.ledger import Run

log = logging.getLogger("floor.agents")
MOST_STEPS = 500  # far more than the longest report has pieces; only a mistake gets there


class State(TypedDict, total=False):
    """Plain values only, because it is stored."""

    plan: dict[str, Any]
    read: int  # pieces done
    facts: Annotated[list[dict[str, Any]], operator.add]
    written: dict[str, Any]
    sentences: list[dict[str, Any]]
    left_out: int


class NothingLeft(Exception):
    """No fact or no sentence passed the check, so there is no file."""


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
        self._note(0, len(plan.pieces) + 1)
        return {"plan": plan.model_dump(mode="json"), "read": 0}

    def read(self, state: State) -> State:
        """One piece of a report. Facts that do not fit their passages go no further."""
        plan, at = Plan.model_validate(state["plan"]), state["read"]
        given = self._passages(plan)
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
        self._note(at + 1)
        return {"read": at + 1, "facts": kept}

    def write(self, state: State) -> State:
        plan = Plan.model_validate(state["plan"])
        facts = [Fact.model_validate(one) for one in state.get("facts", [])]
        if not facts:
            raise NothingLeft
        answer = self._asker.ask(self._run, question_for_writer(plan, facts))
        self._note(len(plan.pieces) + 1)
        return {"written": answer.model_dump()}

    def check(self, state: State) -> State:
        plan = Plan.model_validate(state["plan"])
        facts = [Fact.model_validate(one) for one in state["facts"]]
        written = Written.model_validate(state["written"])
        sentences, problems = checked(written, plan, facts, self._passages(plan))
        self._say("sentences checked", kept=len(sentences), left_out=dict(problems))
        if not sentences:
            raise NothingLeft
        return {
            "sentences": [one.model_dump() for one in sentences],
            "left_out": problems.total(),
        }

    def store(self, state: State) -> State:
        """All of the file or nothing. It takes the place of the last one only now."""
        plan = Plan.model_validate(state["plan"])
        sentences = [Checked.model_validate(one) for one in state["sentences"]]
        with Session(self._engine) as session, session.begin():
            run = session.get_one(FileRun, self._run.id, with_for_update=True)
            # The app can stop after this was stored and before the run noted it.
            already = session.scalar(select(CompanyFile.id).where(CompanyFile.run_id == run.id))
            if already is None:
                session.add(self._file(plan, sentences, state["left_out"]))
            run.state, run.problem, run.ended_at = "done", None, datetime.now(UTC)
        return {}

    def _file(self, plan: Plan, sentences: list[Checked], left_out: int) -> CompanyFile:
        file = CompanyFile(
            company_id=self._company_id,
            run_id=self._run.id,
            made_at=datetime.now(UTC),
            prompts=VERSION,
            answered_by=self._asker.source,
            reader=READER,
            writer=WRITER,
            left_out=left_out,
            withheld=plan.withheld,
        )
        file.texts = [FileText(text_id=one.text_id) for one in plan.texts]
        for at, sentence in enumerate(sentences, start=1):
            if not sentence.sources:
                raise ValueError("a sentence without a source")
            row = FileSentence(position=at, section=sentence.section, text=sentence.text)
            row.sources = [
                FileSource(position=place, **source.model_dump())
                for place, source in enumerate(sentence.sources, start=1)
            ]
            file.sentences.append(row)
        return file

    def _passages(self, plan: Plan) -> dict[str, Given]:
        if self._given is None:
            with Session(self._engine) as session:
                self._given = passages_of(session, plan.texts)
        return self._given

    def _note(self, done: int, steps: int | None = None) -> None:
        """For the screen: how far it is."""
        with Session(self._engine) as session, session.begin():
            run = session.get_one(FileRun, self._run.id)
            run.steps_done, run.steps = done, steps or run.steps

    def _say(self, message: str, **fields: Any) -> None:
        log.info(message, extra={"fields": {"run": self._run.id, **fields}})


def checked(
    written: Written, plan: Plan, facts: list[Fact], given: dict[str, Given]
) -> tuple[list[Checked], Counter[str]]:
    """The sentences that may stand, with their sources, and why the others may not."""
    # The writer saw only the passages that a fact points at. Any other one is a guess.
    places = {name: given[name].place for fact in facts for name in fact.passages}
    kept: list[Checked] = []
    problems: Counter[str] = Counter()
    for section in SECTIONS:
        for one in getattr(written, section):
            if problem := problem_with(one.text, one.passages, places, plan.figures):
                problems[problem] += 1
                continue
            text = filled(one.text, plan.figures)
            if any(text == other.text for other in kept):
                continue
            figures = [
                number for name in HANDLE.findall(one.text) for number in plan.figures[name].figures
            ]
            sources = [
                Source(text_id=given[name].text_id, passage=given[name].number)
                for name in dict.fromkeys(one.passages)
            ]
            sources += [Source(figure_id=number) for number in dict.fromkeys(figures)]
            kept.append(Checked(section=section, text=text, sources=sources))
    return kept, problems


def next_step(state: State) -> Literal["read", "write"]:
    return "read" if state["read"] < len(state["plan"]["pieces"]) else "write"


def work(analyst: Analyst, saver: PostgresSaver, run_id: str) -> None:
    """Runs all steps, or those that are left when the run was begun before."""
    graph = StateGraph(State)
    graph.add_node("plan", analyst.plan)
    graph.add_node("read", analyst.read)
    graph.add_node("write", analyst.write)
    graph.add_node("check", analyst.check)
    graph.add_node("store", analyst.store)
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", next_step)
    graph.add_conditional_edges("read", next_step)
    graph.add_edge("write", "check")
    graph.add_edge("check", "store")
    graph.add_edge("store", END)
    whole = graph.compile(checkpointer=saver)
    config: Any = {"configurable": {"thread_id": run_id}, "recursion_limit": MOST_STEPS}
    # LangGraph can send every step to an outside service when a variable of the computer says so.
    with tracing_context(enabled=False):
        begun = whole.get_state(config).created_at is not None
        # sync: a step is stored before the next one, which may cost money, begins.
        whole.invoke(None if begun else {}, config, durability="sync")
