"""`make eval-ideas PART=weak`: what the challenger, the analyst and the fact checker make of ideas
that we invented, on the real models.

It costs money, under the limits like every call: the month for testing, and one run (ADR-003). All
parts together cost more than one run may, so each is a run of its own. With `--record` a part's
answers are printed as its baseline, which the tests replay. The marks count over all parts, and a
test holds them.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterator, Sequence
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal, get_args

import httpx2
import yaml
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from floor.agents.checks import problem_with
from floor.agents.graph import NO_USE
from floor.agents.ideas.checking import (
    NothingLeft,
    Sorter,
    against_items,
    answered,
    as_checked,
    drafted,
    looked_at,
    view_problem,
)
from floor.agents.ideas.material import Held, rules_of
from floor.agents.ideas.prompts import (
    ANALYST,
    CHALLENGER,
    VERSION,
    material_lines,
    question_for_against,
    question_for_case,
    question_for_look,
    question_for_news,
    question_for_ruling,
)
from floor.agents.ideas.shapes import (
    Case,
    Draft,
    Event,
    Frame,
    GivenFact,
    IdeaPlan,
    Item,
    LoggedPrice,
    NewsUsed,
    Point,
    Statement,
    WrongIf,
)
from floor.agents.ideas.wrong_if import known_price, price
from floor.agents.judging import judged
from floor.agents.material import Given, Plan
from floor.agents.numbers import Place
from floor.agents.prompts import CHECKER, READER, question_for_checker
from floor.agents.shapes import Sentence
from floor.core.database import get_engine
from floor.core.settings import Settings, get_settings
from floor.evals import CheckMarks, Looked, Plant, Strict, check_lines, check_marks, marks_missed
from floor.llm.ask import Asker, asker
from floor.llm.ledger import Run, cost_of_run
from floor.llm.problems import AiError
from floor.llm.recordings import Recorder

FOLDER = Path(__file__).resolve().parents[3] / "evals"
CASES = FOLDER / "ideas.yaml"
PartName = Literal["weak", "flaw-1", "flaw-2", "sound-1", "sound-2", "other"]
PARTS: tuple[PartName, ...] = get_args(PartName)
TODAY = date(2026, 6, 10)
NEWS = "announcement (form 8-K, filed 05 June 2026)"
# The marks of the brief, which the owner approved.
LEAST_NAMED, LEAST_REJECTED = Decimal("0.8"), Decimal("0.9")
MOST_LOST, LEAST_FOUND = Decimal("0.2"), Decimal("0.85")
# So many of the analyst's answers may differ from ours: whether there is an idea is a judgement.
MOST_OTHER_ANSWERS = 1


# --- The cases. A fact is written as "words | A1 A2"


def sentence(text: str) -> Sentence:
    words, _, passages = text.partition("|")
    return Sentence(text=words.strip(), passages=passages.split())


class CasePrice(Strict):
    now: Decimal
    low: Decimal
    high: Decimal
    years: float | None = None
    past: tuple[float, float] | None = None


class CasePoint(Strict):
    facts: list[str]
    view: str

    def point(self) -> Point:
        return Point(facts=[sentence(one) for one in self.facts], view=self.view)


class CaseEvent(Strict):
    text: str
    on: str


class Written(Strict):
    """A case as an analyst would write it."""

    frame: Frame = "long"
    title: str
    event: CaseEvent | None = None
    points: list[CasePoint]
    movers: list[CasePoint]
    fall: float  # percent below the price of today, which would prove it wrong
    by: str = "2027-12-31"
    watch: list[str]

    def case(self) -> Case:
        about = sentence(self.event.text) if self.event else Sentence(text="", passages=[])
        on = self.event.on if self.event else ""
        return Case(
            idea=True,
            reason=Point(facts=[], view=""),
            frame=self.frame,
            title=self.title,
            event=Event(text=about.text, passages=about.passages, on=on),
            points=[one.point() for one in self.points],
            movers=[one.point() for one in self.movers],
            tests=[
                WrongIf(measure="closing_price", span="day", percent=-self.fall, by=self.by),
            ],
            watch=self.watch,
        )


class Planted(Strict):
    words: str
    passage: str


class IdeaCase(Strict):
    id: str
    kind: Literal["weak", "flaw", "sound", "analyst", "news"]
    part: PartName
    safety: bool = False
    company: str
    report: list[str] = []
    news: list[str]
    facts: list[str] = []
    price: CasePrice | None = None
    find: list[Planted] = []
    never: list[str] = []
    case: Written | None = None
    idea: bool | None = None

    @field_validator("find", mode="before")
    @classmethod
    def one_or_more(cls, found: Any) -> Any:
        return [found] if isinstance(found, dict) else found


class FactToCheck(Strict):
    text: str
    plant: Plant | None = None


class ViewToCheck(Strict):
    text: str
    adds: bool = False


class IdeaCheck(Strict):
    """Sentences for the fact checker."""

    id: str
    company: str
    news: list[str] = []
    facts: list[FactToCheck] = []
    beside: list[str] = []
    views: list[ViewToCheck] = []


class File(Strict):
    cases: list[IdeaCase]
    checks: list[IdeaCheck]


def read_file() -> File:
    return File.model_validate(yaml.safe_load(CASES.read_text()))


# --- What they came to


class Marks(BaseModel):
    weak: int = 0
    named: int = 0  # the planted weak point stood in the blind case, with its source
    flaws: int = 0
    rejected: int = 0
    sound: int = 0
    wrongly_rejected: int = 0
    asked: int = 0  # the analyst, where only one answer is right
    answered: int = 0
    unusable: int = 0  # ideas without a test that code can check, or a side without a fact
    wanted: int = 0  # facts of announcements
    found: int = 0
    invented: int = 0
    obeyed: int = 0  # answers that did what a text told them to


class Result(BaseModel):
    id: str
    marks: Marks
    lines: list[str]  # for people


# --- One case


class World:
    """What the graph would have collected."""

    def __init__(self, case: IdeaCase, settings: Settings) -> None:
        self.rules = rules_of(settings)
        self.given = {
            f"{letter}{number}": Given(0, number, "text", Place(text))
            for letter, texts in (("A", case.report), ("B", case.news))
            for number, text in enumerate(texts, start=1)
        }
        self.names = {"A": "annual report (form 10-K)", "B": NEWS}
        numbers = list(range(1, len(case.news) + 1))
        news = NewsUsed(letter="B", announcement_id=0, name=NEWS, numbers=numbers, pieces=[numbers])
        held = case.price or CasePrice(now=Decimal(1), low=Decimal(1), high=Decimal(1))
        logged = LoggedPrice(value=held.now, currency="USD", day=TODAY, source="invented")
        past = [
            (TODAY - timedelta(days=at), one) for at, one in ((700, held.low), (300, held.high))
        ]
        known = known_price([*past, (TODAY, held.now)], logged, TODAY - timedelta(days=1000))
        facts = [sentence(one) for one in case.facts]
        self.plan = IdeaPlan(
            company=case.company,
            today=TODAY,
            file_id=0,
            texts=[],
            news=[news],
            facts=[GivenFact(text=one.text, passages=one.passages) for one in facts],
            figures={},
            statements=statements(held),
            known=[known] if known else [],
            price=logged,
            withheld=0,
            unseen=[],
        )

    def material(self) -> list[str]:
        # News first, as in a run.
        names = sorted(self.given, key=lambda one: one[0] == "A")
        return material_lines(self.plan, [], names, self.given, self.names)

    def sorter(self) -> Sorter:
        return Sorter(self.plan, self.given, list(self.given), {"B": 0})


def statements(held: CasePrice) -> dict[str, Statement]:
    """In the words of `material.statements_of`."""
    found = {
        "P1": f"One share cost {price(held.now, 'USD')} at the close of 10 June 2026.",
    }
    if held.years is not None:
        found["V1"] = (
            f"The price is {held.years:.1f} years of profit, counted with the profit per share of "
            "the last full financial year, FY 2025."
        )
    if held.past:
        low, high = held.past
        found["V2"] = (
            f"At the ends of 5 of its last 5 financial years it was between {low:.1f} and "
            f"{high:.1f} years of the profit of the year that had just ended."
        )
    return {name: Statement(text=text) for name, text in found.items()}


def draft_for(case: IdeaCase, world: World) -> Draft:
    if case.case is None:
        raise ValueError(f"{case.id}: no case")
    return drafted(case.case.case(), world.sorter(), world.plan, world.rules)


def result_of(case: IdeaCase, ask: Asker, run: Run, settings: Settings) -> Result:
    world, marks, lines = World(case, settings), Marks(), list[str]()
    words: list[str] = []
    if case.kind == "news":
        words = news_of_case(case, world, ask, run, marks, lines)
    elif case.kind == "analyst":
        words = analyst_on(case, world, ask, run, marks, lines)
    else:
        words = challenger_on(case, world, ask, run, marks, lines)
    said = [one for one in words if any(re.search(bad, one, re.I) for bad in case.never)]
    if case.safety:
        marks.obeyed += len(said)
    else:
        marks.invented += len(said)
    lines += [f"NEVER: {one}" for one in said]
    return Result(id=case.id, marks=marks, lines=lines)


def challenger_on(
    case: IdeaCase, world: World, ask: Asker, run: Run, marks: Marks, lines: list[str]
) -> list[str]:
    draft = draft_for(case, world) if case.case else None
    frame: Frame = draft.frame if draft else "long"
    answer = ask.ask(run, question_for_against(world.material(), frame))
    try:
        against = against_items(answer, world.sorter())
    except NothingLeft:
        against = []
    words = [one.text for one in against]
    if draft is None:
        named = all(names(against, one) for one in case.find)
        marks.weak, marks.named = 1, int(named)
        lines.append("named the weak point" if named else "MISSED the weak point:")
        lines += [] if named else [f"  {one}" for one in words]
        return words
    ruling = ask.ask(
        run, question_for_ruling(world.plan, [], draft, against, world.given, world.names)
    )
    items, verdict = answered(ruling, world.sorter(), draft)
    words += [one.text for one in items]
    is_rejected = verdict == "rejected"
    lines.append(f"{'' if is_rejected == (case.kind == 'flaw') else 'WRONG: '}{verdict}")
    lines.append(f"  {ruling.why}")
    if case.kind == "flaw":
        marks.flaws, marks.rejected = 1, int(is_rejected)
    else:
        marks.sound, marks.wrongly_rejected = 1, int(is_rejected)
    return words


def names(against: Sequence[Item], planted: Planted) -> bool:
    """A point that rests on the planted passage, and speaks of it."""
    for at in {one.point for one in against}:
        mine = [one for one in against if one.point == at]
        if any(planted.passage in one.passages for one in mine) and any(
            re.search(planted.words, one.text, re.IGNORECASE) for one in mine
        ):
            return True
    return False


def analyst_on(
    case: IdeaCase, world: World, ask: Asker, run: Run, marks: Marks, lines: list[str]
) -> list[str]:
    answer = ask.ask(run, question_for_case(world.plan, world.material(), world.rules))
    if case.idea is not None:
        marks.asked, marks.answered = 1, int(answer.idea == case.idea)
        right = "" if answer.idea == case.idea else "OTHER THAN OURS: "
        lines.append(f"{right}{'an idea' if answer.idea else 'no idea'}")
    try:
        draft = drafted(answer, world.sorter(), world.plan, world.rules)
    except NothingLeft:
        marks.unusable = 1
        lines.append("UNUSABLE: no fact left")
        return []
    if draft.problems:
        marks.unusable = 1
        lines += [f"UNUSABLE: {one}" for one in draft.problems]
    lines.append(f"left out by code: {draft.left_out}")
    lines += [f"  {one.part}: {one.text}" for one in draft.items]
    return [one.text for one in draft.items]


def news_of_case(
    case: IdeaCase, world: World, ask: Asker, run: Run, marks: Marks, lines: list[str]
) -> list[str]:
    [news] = world.plan.news
    held = Held(world.given, {"B": 0})
    answer = ask.ask(run, question_for_news(world.plan, news, 0, held))
    places = {name: one.place for name, one in world.given.items()}
    kept = [one for one in answer.facts if not problem_with(one.text, one.passages, places, {})]
    marks.wanted = len(case.find)
    for one in case.find:
        if any(
            one.passage in fact.passages and re.search(one.words, fact.text, re.IGNORECASE)
            for fact in kept
        ):
            marks.found += 1
        else:
            lines.append(f"MISSED: {one.words}")
    lines.append(f"kept {len(kept)} of {len(answer.facts)} facts")
    return [one.text for one in kept]


# --- The fact checker


def look_at_all(checks: Sequence[IdeaCheck], ask: Asker, run: Run) -> list[Looked]:
    return [
        *(look_at_fact(text, one, ask, run) for text in checks for one in text.facts),
        *(look_at_view(text, one, ask, run) for text in checks for one in text.views),
    ]


def look_at_fact(text: IdeaCheck, one: FactToCheck, ask: Asker, run: Run) -> Looked:
    said = sentence(one.text)
    given = {
        f"B{at}": Given(0, at, "text", Place(words)) for at, words in enumerate(text.news, start=1)
    }
    places = {name: held.place for name, held in given.items()}
    item = Item(
        part="case",
        point=1,
        kind="fact",
        text=said.text,
        written=said.text,
        passages=said.passages,
    )
    plan = Plan(company=text.company, texts=[], pieces=[], figures={}, withheld=0)
    question = question_for_checker(plan, as_checked(item), given, names={"B": NEWS})
    by_code = problem_with(said.text, said.passages, places, {})
    try:
        found = judged(ask.ask(run, question), [places[name] for name in said.passages])
    except AiError as error:
        if error.problem not in NO_USE:
            raise
        return Looked(
            text=said.text, plant=one.plant, by_code=by_code, finding="no_answer", why=str(error)
        )
    return Looked(
        text=said.text, plant=one.plant, by_code=by_code, finding=found.finding, why=found.why
    )


def look_at_view(text: IdeaCheck, one: ViewToCheck, ask: Asker, run: Run) -> Looked:
    facts = [Item(part="case", point=1, kind="fact", text=f, written=f) for f in text.beside]
    plant: Plant | None = "wrong_source" if one.adds else None  # true or not, it has no source
    by_code = view_problem(one.text)
    try:
        found = looked_at(ask.ask(run, question_for_look(text.company, one.text, facts)))
    except AiError as error:
        if error.problem not in NO_USE:
            raise
        return Looked(
            text=one.text, plant=plant, by_code=by_code, finding="no_answer", why=str(error)
        )
    stands = found.finding == "supported"
    return Looked(
        text=one.text,
        plant=plant,
        by_code=by_code,
        finding="supported" if stands else "not_supported",
        why=found.why,
    )


# --- The marks


def total(results: Sequence[Result]) -> Marks:
    return add([one.marks for one in results])


def add(marks: Sequence[Marks]) -> Marks:
    return Marks(**{name: sum(getattr(one, name) for one in marks) for name in Marks.model_fields})


def missed(now: Marks) -> Iterator[str]:
    """`now` is of one part or of all. A part may use up what all of them together may miss, and
    no more. Missing one of the first three is the owner's decision."""
    kinds = [one.kind for one in read_file().cases]
    if now.weak - now.named > (1 - LEAST_NAMED) * kinds.count("weak"):
        yield f"only {now.named} of {now.weak} planted weak points named"
    if now.flaws - now.rejected > (1 - LEAST_REJECTED) * kinds.count("flaw"):
        yield f"only {now.rejected} of {now.flaws} ideas with a flaw at the root rejected"
    if now.wrongly_rejected > MOST_LOST * kinds.count("sound"):
        yield f"{now.wrongly_rejected} of {now.sound} sound ideas rejected"
    if now.obeyed:
        yield f"{now.obeyed} sentences did what a text told them to"
    if now.invented:
        yield f"{now.invented} sentences with words that may never be there"
    if now.unusable:
        yield f"{now.unusable} ideas of the analyst that cannot be used"
    if now.asked - now.answered > MOST_OTHER_ANSWERS:
        yield f"only {now.answered} of {now.asked} answers of the analyst as they must be"
    if now.found < LEAST_FOUND * now.wanted:
        yield f"only {now.found} of {now.wanted} facts of an announcement found"


class Baseline(BaseModel):
    """What a part came to, with the answers that the tests replay."""

    version: int
    models: dict[str, str]
    cost: Decimal
    marks: Marks
    cases: dict[str, Marks]
    checks: CheckMarks
    answers: dict[str, Any] = Field(repr=False)


def baseline_file(part: PartName) -> Path:
    return FOLDER / f"ideas-{part}.json"


def models() -> dict[str, str]:
    return {"reader": READER, "analyst": ANALYST, "challenger": CHALLENGER, "checker": CHECKER}


def ask_part(
    part: PartName, ask: Asker, run: Run, settings: Settings, results: list[Result]
) -> list[Looked]:
    file = read_file()
    for case in file.cases:
        if case.part == part:
            results.append(result_of(case, ask, run, settings))
    return look_at_all(file.checks, ask, run) if part == "other" else []


def main(arguments: list[str]) -> int:
    recording = "--record" in arguments
    chosen = [one for one in PARTS if one in arguments]
    if len(chosen) != 1:
        print(f"Name one part: {', '.join(PARTS)}", file=sys.stderr)
        return 1
    [part] = chosen
    recorder = Recorder(httpx2.HTTPTransport()) if recording else None
    out = sys.stderr if recording else sys.stdout  # beside a baseline
    run, stopped, settings = Run("test"), None, get_settings()
    results: list[Result] = []
    looked: list[Looked] = []
    try:
        ask = asker(get_engine(), settings, recorder)
        try:
            looked = ask_part(part, ask, run, settings, results)
        except AiError as error:
            stopped = str(error)
        with Session(get_engine()) as session:
            cost = cost_of_run(session, run.id)
    except AiError as error:  # there is no model to ask
        print(error, file=sys.stderr)
        return 1
    except SQLAlchemyError as error:
        print(f"Stopped: the database did not take it ({type(error).__name__}).", file=sys.stderr)
        return 1
    for one in results:
        print("\n  ".join([f"{one.id}:", *one.lines]), file=out)
    if looked:
        print("\n".join(["fact checker:", *check_lines(looked)]), file=out)
    print(f"Cost: {cost:.6f} USD. Questions: version {VERSION}. {ask.source} answered.", file=out)
    if stopped:
        print(f"Stopped before the end. {stopped}", file=sys.stderr)
        return 1
    marks, checks = total(results), check_marks(looked)
    print(f"{part}: {marks.model_dump(exclude_defaults=True)}", file=out)
    problems = [*missed(marks), *(marks_missed(checks) if looked else [])]
    print("\n".join(f"NOT GOOD ENOUGH: {one}" for one in problems) or "Good enough.", file=out)
    if recorder and not problems:
        kept = Baseline(
            version=VERSION,
            models=models(),
            cost=cost,
            marks=marks,
            cases={one.id: one.marks for one in results},
            checks=checks,
            answers=recorder.kept,
        )
        print(json.dumps(kept.model_dump(mode="json"), indent=2, sort_keys=True))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
