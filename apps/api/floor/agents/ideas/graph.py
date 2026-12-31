"""An idea: collect, the case, the case against (blind), the verdict, one revision, check, log.

Each step is saved before the next begins, and one question to a model is one step, so no answer
that was saved is asked for, or paid for, again (as in `agents/graph.py`). The order is plain code.
No path leads to a second revision, and nothing is logged before the challenger and the fact
checker have finished.
"""

from __future__ import annotations

import logging
import operator
from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal, TypedDict

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from floor.agents.checks import problem_with
from floor.agents.graph import MOST_STEPS, NO_USE
from floor.agents.ideas.checking import (
    NothingLeft,
    Sorter,
    against_items,
    all_looked,
    answered,
    as_checked,
    beside,
    drafted,
    facts_to_judge,
    looked_at,
    lost_points,
    must_stand,
    views_to_judge,
)
from floor.agents.ideas.material import (
    Held,
    given_to_all,
    held_of,
    names_of,
    places_of,
    plan_of,
    published,
    rules_of,
)
from floor.agents.ideas.models import Doing, Idea, IdeaRun, IdeaSentence, IdeaSource, IdeaTest
from floor.agents.ideas.prompts import (
    ANALYST,
    CHALLENGER,
    VERSION,
    material_lines,
    question_for_against,
    question_for_case,
    question_for_look,
    question_for_news,
    question_for_revision,
    question_for_ruling,
)
from floor.agents.ideas.shapes import (
    Against,
    Case,
    Draft,
    GivenFact,
    IdeaPlan,
    Item,
    Looked,
    Ruling,
    Verdict,
)
from floor.agents.ideas.wrong_if import last_day
from floor.agents.judging import judged
from floor.agents.material import Plan
from floor.agents.prompts import CHECKER, READER, question_for_checker
from floor.companies.models import Company
from floor.core.settings import Settings
from floor.llm.ask import Asker
from floor.llm.ledger import Run
from floor.llm.problems import AiError

log = logging.getLogger("floor.agents")


class State(TypedDict, total=False):
    """Plain values only, because it is stored."""

    plan: dict[str, Any]
    published: list[str]
    read: int  # pieces of long announcements done
    news: Annotated[list[dict[str, Any]], operator.add]  # facts of them
    draft: dict[str, Any]  # the case as it stands now
    against: dict[str, Any]  # the challenger's items, and how many sentences were left out
    ruling: dict[str, Any]  # on the first case
    ruling_items: list[dict[str, Any]]
    words_lost: int  # sentences of the last ruling that code left out
    verdict: Verdict
    revised: bool
    items: list[dict[str, Any]]  # of the whole card
    facts: Annotated[list[dict[str, Any]], operator.add]  # what the checker found
    views: Annotated[list[dict[str, Any]], operator.add]


class NoTest(Exception):
    """After the revision the idea still lacks a test that code can check, or its dated event, or
    it has another time frame than the one that the challenger wrote for."""


class Unchecked(Exception):
    """The fact checker gave too few answers that can be used, so nobody checked the card."""


class RejectedAndEmpty(Exception):
    """The challenger rejected it, and a side has no fact left. No card, and the company rests."""


class Floor:
    """The steps of one run."""

    def __init__(
        self,
        engine: Engine,
        settings: Settings,
        asker: Asker,
        run: Run,
        company_id: int,
        today: date,
    ) -> None:
        self._engine, self._settings, self._today = engine, settings, today
        self._asker, self._run, self._company_id = asker, run, company_id
        self._rules = rules_of(settings)
        self._held: Held | None = None

    def plan(self, state: State) -> State:
        with Session(self._engine) as session:
            company = session.get_one(Company, self._company_id)
            plan = plan_of(session, company, self._settings, self._today)
            there = published(session, company)
        self._note("reading" if pieces_of(plan) else "writing")
        return {"plan": plan.model_dump(mode="json"), "published": there, "read": 0}

    def read(self, state: State) -> State:
        """One piece of a long announcement. Facts that do not fit their passages go no further."""
        plan, at, held = plan_in(state), state["read"], self._passages(state)
        news, piece = pieces_of(plan)[at]
        answer = self._asker.ask(self._run, question_for_news(plan, news, piece, held))
        shown = places_of([f"{news.letter}{one}" for one in news.pieces[piece]], held.given)
        found = [(one, problem_with(one.text, one.passages, shown, {})) for one in answer.facts]
        kept = [
            GivenFact(text=one.text, passages=one.passages).model_dump()
            for one, problem in found
            if not problem
        ]
        why = ", ".join(sorted(problem for _, problem in found if problem))
        self._say("facts of an announcement", kept=len(kept), of=len(found), refused=why)
        if at + 1 == len(pieces_of(plan)):
            self._note("writing")
        return {"read": at + 1, "news": kept}

    def write(self, state: State) -> State:
        plan = plan_in(state)
        case = self._asker.ask(
            self._run, question_for_case(plan, self._material(state), self._rules)
        )
        draft = drafted(case, self._sorter(state), plan, self._rules)
        self._say("a case", idea=draft.idea, left_out=draft.left_out, problems=len(draft.problems))
        self._note("challenging" if draft.idea else "checking")
        return {"draft": draft.model_dump(mode="json"), "revised": False}

    def challenge(self, state: State) -> State:
        """Blind: the question takes the material and the time frame, and nothing of the case."""
        frame = draft_in(state).frame
        answer: Against = self._asker.ask(
            self._run, question_for_against(self._material(state), frame)
        )
        sorter = self._sorter(state)
        items = against_items(answer, sorter)
        self._note("judging")
        return {
            "against": {
                "items": [one.model_dump() for one in items],
                "left_out": sorter.left_out,
            }
        }

    def rule(self, state: State) -> State:
        ruling, items, verdict, lost = self._ruled(state, first=())
        self._say("a verdict", verdict=verdict)
        self._note("revising" if needs_revision(draft_in(state), verdict) else "checking")
        return {
            "ruling": ruling.model_dump(),
            "ruling_items": items,
            "words_lost": lost,
            "verdict": verdict,
        }

    def revise(self, state: State) -> State:
        """The one revision."""
        plan, ruling = plan_in(state), Ruling.model_validate(state["ruling"])
        case: Case = self._asker.ask(
            self._run,
            question_for_revision(
                plan,
                self._material(state),
                self._rules,
                draft_in(state),
                ruling.answers,
                ruling.to_fix,
                ruling.why,
            ),
        )
        draft = drafted(case, self._sorter(state), plan, self._rules)
        if draft.problems or (draft.idea and draft.frame != draft_in(state).frame):
            raise NoTest
        self._note("judging" if draft.idea else "checking")
        return {"draft": draft.model_dump(mode="json"), "revised": True}

    def rule_again(self, state: State) -> State:
        """The final verdict, on the revised case."""
        first = [Item.model_validate(one) for one in state["ruling_items"]]
        _, items, verdict, lost = self._ruled(state, first)
        self._say("the final verdict", verdict=verdict)
        self._note("checking")
        return {"ruling_items": items, "words_lost": lost, "verdict": verdict}

    def _ruled(
        self, state: State, first: Sequence[Item]
    ) -> tuple[Ruling, list[dict[str, Any]], Verdict, int]:
        plan, draft, held = plan_in(state), draft_in(state), self._passages(state)
        ruling = self._asker.ask(
            self._run,
            question_for_ruling(
                *(plan, news_in(state), draft, against_in(state), held.given, names_of(plan)),
                first=first,
            ),
        )
        sorter = self._sorter(state)
        items, verdict = answered(ruling, sorter, draft)
        return ruling, [one.model_dump() for one in items], verdict, sorter.left_out

    def gather(self, state: State) -> State:
        """All sentences of the card, for the fact checker."""
        draft = draft_in(state)
        items = [one.model_dump() for one in draft.items]
        if draft.idea:
            items += state["against"]["items"] + state["ruling_items"]
        known = [Item.model_validate(one) for one in items]
        checks = len(facts_to_judge(known)) + sum(one.kind == "view" for one in known)
        self._note("checking", 0, checks)
        return {"items": items}

    def judge_fact(self, state: State) -> State:
        """The fact checker reads one sentence and its passages, and nothing else."""
        plan, items, held = plan_in(state), items_in(state), self._passages(state)
        done = len(state.get("facts", []))
        item = items[facts_to_judge(items)[done]]
        # The question knows a company file's plan, of which it needs no more than this.
        needed = Plan(
            company=plan.company, texts=plan.texts, pieces=[], figures=plan.figures, withheld=0
        )
        question = question_for_checker(needed, as_checked(item), held.given, names=names_of(plan))
        try:
            verdict = self._asker.ask(self._run, question)
        except AiError as error:
            looked = no_use(error)
        else:
            found = judged(verdict, [held.given[name].place for name in item.passages])
            looked = Looked(finding=found.finding, why=found.why, quotes=found.quotes)
        self._note("checking", done + 1)
        return {"facts": [looked.model_dump()]}

    def judge_view(self, state: State) -> State:
        """The same model asks of a view whether it brings in a fact of its own."""
        items = items_in(state)
        facts = facts_found(state)
        done = len(state.get("views", []))
        item = items[views_to_judge(items, facts)[done]]
        question = question_for_look(plan_in(state).company, item.text, beside(item, items, facts))
        try:
            looked = looked_at(self._asker.ask(self._run, question))
        except AiError as error:
            looked = no_use(error)
        self._note("checking", len(facts) + done + 1)
        return {"views": [looked.model_dump()]}

    def store(self, state: State) -> State:
        """All of the card or nothing."""
        items, draft = items_in(state), draft_in(state)
        # It fails when an answer of the fact checker is missing.
        facts, views = looked_in(state, "facts"), looked_in(state, "views")
        looked = all_looked(items, facts, views)
        without = sum(one.finding == "no_answer" for one in [*facts, *views])
        if 100 * without > self._settings.idea_most_unanswered * len([*facts, *views]):
            raise Unchecked
        if draft.idea:
            try:
                must_stand(items, looked, draft.frame)
            except NothingLeft:
                if state["verdict"] == "rejected":
                    raise RejectedAndEmpty from None
                raise
        stands = sum(one.finding == "supported" for one in looked.values())
        self._say("a card", idea=draft.idea, looked=len(looked), stands=stands)
        with Session(self._engine) as session, session.begin():
            run = session.get_one(IdeaRun, self._run.id, with_for_update=True)
            # The app can stop after this was stored and before the run noted it.
            already = session.scalar(select(Idea.id).where(Idea.run_id == run.id))
            if already is None:
                session.add(self._idea(state, items, looked, draft))
            run.state, run.problem, run.ended_at = "done", None, datetime.now(UTC)
        return {}

    def _idea(
        self, state: State, items: Sequence[Item], looked: dict[int, Looked], draft: Draft
    ) -> Idea:
        plan = plan_in(state)
        against = state["against"]["left_out"] + state["words_lost"] if draft.idea else 0
        idea = Idea(
            company_id=self._company_id,
            run_id=self._run.id,
            made_at=datetime.now(UTC),
            outcome=outcome_of(state, items, looked) if draft.idea else "none",
            frame=draft.frame if draft.idea else None,
            ends_on=last_day(draft.frame, plan.today, self._rules) if draft.idea else None,
            event_on=draft.event_on,
            revised=state["revised"],
            price=plan.price.value,
            price_day=plan.price.day,
            price_currency=plan.price.currency,
            price_source=plan.price.source,
            file_id=plan.file_id,
            published=state["published"],
            unseen=plan.unseen,
            left_out=draft.left_out + against,
            withheld=plan.withheld,
            prompts=VERSION,
            answered_by=self._asker.source,
            reader=READER,
            analyst=ANALYST,
            challenger=CHALLENGER,
            checker=CHECKER,
        )
        for at, one in enumerate(items):
            found = looked.get(at)
            stands = found is None or found.finding == "supported"
            row = IdeaSentence(
                position=at + 1,
                part=one.part,
                point=one.point,
                kind=one.kind,
                text=one.text,
                holds=one.holds,
                finding=None if stands or found is None else found.finding,
                why="" if stands or found is None else found.why,
                quotes=found.quotes if found else [],
            )
            row.sources = [
                IdeaSource(
                    position=place,
                    text_id=source.text_id,
                    passage=source.passage if source.text_id is not None else None,
                    announcement_id=source.announcement_id,
                    announcement_passage=(
                        source.passage if source.announcement_id is not None else None
                    ),
                    figure_id=source.figure_id,
                )
                for place, source in enumerate(one.sources, start=1)
            ]
            idea.sentences.append(row)
        idea.tests = [
            IdeaTest(position=at, way="below", **one.model_dump())
            for at, one in enumerate(draft.tests, start=1)
        ]
        return idea

    def _passages(self, state: State) -> Held:
        if self._held is None:
            with Session(self._engine) as session:
                self._held = held_of(session, plan_in(state))
        return self._held

    def _shown(self, state: State) -> list[str]:
        return given_to_all(
            *(plan_in(state), news_in(state), self._passages(state)),
            self._settings.idea_characters,
        )

    def _material(self, state: State) -> list[str]:
        plan, held = plan_in(state), self._passages(state)
        return material_lines(plan, news_in(state), self._shown(state), held.given, names_of(plan))

    def _sorter(self, state: State) -> Sorter:
        """A writer may name only passages that it saw, or whose fact it saw."""
        plan, news, held = plan_in(state), news_in(state), self._passages(state)
        seen = [*self._shown(state), *(n for one in [*news, *plan.facts] for n in one.passages)]
        return Sorter(plan, held.given, list(dict.fromkeys(seen)), held.announcement)

    def _note(self, doing: Doing, done: int = 0, steps: int | None = None) -> None:
        """For the screen: how far it is."""
        with Session(self._engine) as session, session.begin():
            run = session.get_one(IdeaRun, self._run.id)
            run.doing, run.steps_done, run.steps = doing, done, steps or run.steps

    def _say(self, message: str, **fields: Any) -> None:
        log.info(message, extra={"fields": {"run": self._run.id, **fields}})


def outcome_of(state: State, items: Sequence[Item], looked: dict[int, Looked]) -> Verdict:
    """The verdict came before the check of the facts. Code lowers it, and never lifts it."""
    verdict = state["verdict"]
    return "doubts" if verdict == "stands" and lost_points(items, looked) else verdict


def no_use(error: AiError) -> Looked:
    """About one sentence that is no reason to stop: it counts as not supported."""
    if error.problem not in NO_USE:
        raise error
    return Looked(finding="no_answer")


def pieces_of(plan: IdeaPlan) -> list[tuple[Any, int]]:
    return [(one, at) for one in plan.news for at in range(len(one.pieces))]


def plan_in(state: State) -> IdeaPlan:
    return IdeaPlan.model_validate(state["plan"])


def draft_in(state: State) -> Draft:
    return Draft.model_validate(state["draft"])


def news_in(state: State) -> list[GivenFact]:
    return [GivenFact.model_validate(one) for one in state.get("news", [])]


def against_in(state: State) -> list[Item]:
    return [Item.model_validate(one) for one in state["against"]["items"]]


def items_in(state: State) -> list[Item]:
    return [Item.model_validate(one) for one in state["items"]]


def looked_in(state: State, which: Literal["facts", "views"]) -> list[Looked]:
    answers: Sequence[dict[str, Any]] = state.get(which, [])
    return [Looked.model_validate(one) for one in answers]


def facts_found(state: State) -> dict[int, Looked]:
    return dict(zip(facts_to_judge(items_in(state)), looked_in(state, "facts"), strict=True))


def needs_revision(draft: Draft, verdict: Verdict) -> bool:
    """A rejected idea is not mended: no wording cures a flaw at its root."""
    return verdict == "doubts" or (verdict == "stands" and bool(draft.problems))


def after_reading(state: State) -> Literal["read", "write"]:
    return "read" if state["read"] < len(pieces_of(plan_in(state))) else "write"


def after_case(state: State) -> Literal["challenge", "gather"]:
    return "challenge" if draft_in(state).idea else "gather"


def after_rule(state: State) -> Literal["revise", "gather"]:
    return "revise" if needs_revision(draft_in(state), state["verdict"]) else "gather"


def after_revision(state: State) -> Literal["rule_again", "gather"]:
    return "rule_again" if draft_in(state).idea else "gather"


def after_check(state: State) -> Literal["judge_fact", "judge_view", "store"]:
    items = items_in(state)
    if len(state.get("facts", [])) < len(facts_to_judge(items)):
        return "judge_fact"
    if len(state.get("views", [])) < len(views_to_judge(items, facts_found(state))):
        return "judge_view"
    return "store"


def work(floor: Floor, saver: PostgresSaver, run_id: str) -> None:
    """Runs all steps, or those that are left when the run was begun before."""
    graph = StateGraph(State)
    graph.add_node("plan", floor.plan)
    graph.add_node("read", floor.read)
    graph.add_node("write", floor.write)
    graph.add_node("challenge", floor.challenge)
    graph.add_node("rule", floor.rule)
    graph.add_node("revise", floor.revise)
    graph.add_node("rule_again", floor.rule_again)
    graph.add_node("gather", floor.gather)
    graph.add_node("judge_fact", floor.judge_fact)
    graph.add_node("judge_view", floor.judge_view)
    graph.add_node("store", floor.store)
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", after_reading)
    graph.add_conditional_edges("read", after_reading)
    graph.add_conditional_edges("write", after_case)
    graph.add_edge("challenge", "rule")
    graph.add_conditional_edges("rule", after_rule)
    graph.add_conditional_edges("revise", after_revision)
    graph.add_edge("rule_again", "gather")
    for step in ("gather", "judge_fact", "judge_view"):
        graph.add_conditional_edges(step, after_check)
    graph.add_edge("store", END)
    whole = graph.compile(checkpointer=saver)
    config: Any = {"configurable": {"thread_id": run_id}, "recursion_limit": MOST_STEPS}
    # LangGraph can send every step to an outside service when a variable of the computer says so.
    with tracing_context(enabled=False):
        begun = whole.get_state(config).created_at is not None
        # sync: a step is stored before the next one, which may cost money, begins.
        whole.invoke(None if begun else {}, config, durability="sync")
