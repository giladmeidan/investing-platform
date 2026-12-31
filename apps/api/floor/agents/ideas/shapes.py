"""What goes between the steps of an idea, and the forms in which the models must answer."""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from floor.agents.material import TextUsed
from floor.agents.shapes import Figure, Finding, Line, Names, Sentence

Frame = Literal["short", "long"]
Measure = Literal[
    "closing_price",
    "sales",
    "operating_profit",
    "net_profit",
    "operating_cash_flow",
    "sales_growth",
    "operating_margin",
]
Span = Literal["day", "year", "quarter"]
Verdict = Literal["stands", "doubts", "rejected"]
Holds = Literal["holds", "weak", "fails"]


# --- The answers of the models


class NewsFacts(BaseModel):
    """What the reader takes out of a long announcement."""

    facts: list[Sentence]

    @classmethod
    def invented(cls, prompt: str) -> str:
        found = re.findall(r'<passage id="(\w+)" kind="text">\n(.*?)\n</passage>', prompt, re.S)
        facts = [Sentence(text=first_words(text), passages=[one]) for one, text in found[:3]]
        return cls(facts=facts).model_dump_json()


class Point(BaseModel):
    """Facts with their sources, and what the writer makes of them, in words without a number."""

    facts: list[Sentence]
    view: Line


class Event(BaseModel):
    """What a short idea waits for. Empty for a long one."""

    text: Line
    passages: Names
    on: Line  # such as 2027-02-14


class WrongIf(BaseModel):
    """The idea is wrong when this measure is below a value by a day. Code works it out."""

    measure: Measure
    span: Span
    percent: float  # a change from the newest value; for a growth or a margin the value itself
    by: Line  # such as 2027-12-31


class Case(BaseModel):
    """The analyst's answer: an idea, or why there is none."""

    idea: bool
    reason: Point  # why there is no idea; empty when there is one
    frame: Frame
    title: Line
    event: Event
    points: list[Point]
    movers: list[Point]
    tests: list[WrongIf]
    watch: list[Line]  # what the owner would have to look at

    @classmethod
    def invented(cls, prompt: str) -> str:
        """For the made-up model: the facts it was given, and a planted mistake on the way."""
        facts = facts_in(prompt)
        first, last = facts[0], facts[-1]
        nothing = Point(facts=[], view="")
        until = re.findall(r"by (\d{4}-\d\d-\d\d) at the latest", prompt)[-1]
        wrong = Sentence(text="It has 987,654 invented shops.", passages=first.passages)
        unfounded = Sentence(text="Everybody likes the company.", passages=last.passages)
        return cls(
            idea=True,
            reason=nothing,
            frame="long",
            title="What it sells keeps its customers",
            event=Event(text="", passages=[], on=""),
            points=[
                Point(facts=[first, wrong], view="That speaks for a business that lasts."),
                Point(
                    facts=[*facts[1:2], unfounded],
                    view="That could carry it further.",
                ),
            ],
            movers=[Point(facts=[last], view="More of this would help.")],
            tests=[WrongIf(measure="closing_price", span="day", percent=-20, by=until)],
            watch=["Customers begin to leave."],
        ).model_dump_json()


class Against(BaseModel):
    """The strongest case against buying, by a challenger who has not seen the idea."""

    points: list[Point]

    @classmethod
    def invented(cls, prompt: str) -> str:
        facts = facts_in(prompt)
        view = "That could go wrong."
        return cls(points=[Point(facts=[one], view=view) for one in facts[-2:]]).model_dump_json()


class Answer(BaseModel):
    id: Line  # of a point of the case
    why: Line
    finding: Holds


class Ruling(BaseModel):
    """The challenger on the case. The reasons come before what they lead to."""

    answers: list[Answer]
    to_fix: list[Line]  # for the analyst's one revision
    why: Line
    verdict: Verdict

    @classmethod
    def invented(cls, prompt: str) -> str:
        """For the made-up model: doubts at first, and after the revision it stands."""
        names = re.findall(r'<point id="(\d+)">', prompt)
        again = "<your_first_answers>" in prompt
        finding: Holds = "holds" if again else "weak"
        answers = [Answer(id=one, why="Its facts say so.", finding=finding) for one in names]
        return cls(
            answers=answers,
            to_fix=[] if again else ["Say it with more care."],
            why="The facts carry it." if again else "It says more than the facts carry.",
            verdict="stands" if again else "doubts",
        ).model_dump_json()


class Look(BaseModel):
    """The fact checker on a view. The words that decide come first."""

    added: list[Line]
    why: Line
    only_a_view: bool
    order_or_promise: bool

    @classmethod
    def invented(cls, prompt: str) -> str:
        return cls(
            added=[], why="It only judges.", only_a_view=True, order_or_promise=False
        ).model_dump_json()


def first_words(text: str) -> str:
    return text.split(". ")[0].rstrip(".")[:200] + "."


def facts_in(prompt: str) -> list[Sentence]:
    found = re.findall(r'<fact from="([\w ]+)">(.*?)</fact>', prompt)
    return [Sentence(text=text, passages=names.split()) for names, text in found]


# --- What a run works with. A step stores it, so it holds plain values only


class NewsUsed(BaseModel):
    """An announcement, whose passages are named with its letter."""

    letter: str
    announcement_id: int
    name: str  # for the models: "announcement (form 8-K, filed 3 May 2026)"
    numbers: list[int]  # of its passages, without those that talk to a machine
    pieces: list[list[int]]  # for the reader; empty when it is short and given as it is


class GivenFact(BaseModel):
    text: str
    passages: list[str]


class Statement(BaseModel):
    """A sentence that code wrote from our prices and figures. A model may only name it."""

    text: str
    figures: list[int] = []  # the stored figures behind it


class KnownValue(BaseModel):
    label: str
    end: date
    value: Decimal
    filed_on: date | None  # empty for a price


class Known(BaseModel):
    """What we know of one measure, newest first."""

    measure: Measure
    span: Span
    currency: str | None  # empty: a part, such as 0.12
    values: list[KnownValue]


class LoggedPrice(BaseModel):
    value: Decimal
    currency: str
    day: date
    source: str


class IdeaPlan(BaseModel):
    company: str
    today: date
    file_id: int
    texts: list[TextUsed]
    news: list[NewsUsed]
    facts: list[GivenFact]  # of the company file
    figures: dict[str, Figure]
    statements: dict[str, Statement]
    known: list[Known]
    price: LoggedPrice
    withheld: int
    unseen: list[str]


# --- What becomes of the answers

Part = Literal[
    "reason", "title", "event", "case", "movers", "watch", "against", "answers", "verdict"
]
Kind = Literal["fact", "statement", "view"]
# Beyond what the fact checker finds. "adds": a view that brings in a fact of its own.
# "no_fact": a view whose facts did not stand. The rest is the check by code.
ItemFinding = (
    Finding
    | Literal["adds", "no_fact", "number", "banned", "no_source", "no_such_source", "odd_text"]
)


class IdeaSource(BaseModel):
    text_id: int | None = None
    announcement_id: int | None = None
    passage: int | None = None
    figure_id: int | None = None


class Item(BaseModel):
    """One sentence of a card, whoever wrote it."""

    part: Part
    point: int  # sentences with the same number belong together
    kind: Kind
    text: str  # as the owner reads it
    written: str  # as the model wrote it
    passages: list[str] = []
    sources: list[IdeaSource] = []
    holds: Holds | None = None  # for the challenger's answers


class Looked(BaseModel):
    """What the check made of a sentence. Only "supported" stands."""

    finding: ItemFinding
    why: str = ""
    quotes: list[str] = []


class MadeTest(BaseModel):
    """A "wrong if" that code can check: the measure is below the value by a day."""

    measure: Measure
    span: Span
    value: Decimal
    currency: str | None
    from_value: Decimal
    from_label: str
    by: date


class Draft(BaseModel):
    """An idea after the check by code."""

    idea: bool
    frame: Frame
    event_on: date | None
    items: list[Item]
    tests: list[MadeTest]
    left_out: int
    problems: list[str]  # for the analyst's revision: without these solved there is no card
