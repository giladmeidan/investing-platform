"""Which sentences of a card stand. Pure.

A fact has its passages and goes through the same check by code, and the same fact checker, as in a
company file. What someone makes of the facts is a view: it holds no number, and a second question
to the fact checker asks whether it brings in a fact of its own. Views are judged after the facts,
beside those that stood.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import date

from floor.agents.checks import HANDLE, MOST_CHARACTERS, filled, problem_with
from floor.agents.ideas.shapes import (
    Against,
    Answer,
    Case,
    Draft,
    Event,
    IdeaPlan,
    IdeaSource,
    Item,
    ItemFinding,
    Look,
    Looked,
    MadeTest,
    Part,
    Point,
    Ruling,
    Verdict,
)
from floor.agents.ideas.wrong_if import Rules, day_of, last_day, made
from floor.agents.judging import MOST_WHY
from floor.agents.material import Given
from floor.agents.numbers import DIGITS, FRACTION, WORD, Place, dates_in, years_alone
from floor.agents.shapes import Checked, Sentence

ONLY_NAMED = re.compile(r"\{([A-Z]\d+)\}\.?")
# What no card may say, whoever says it: a promise, a price to expect, a score, an order.
BANNED = re.compile(
    r"\b(?:price targets?|target prices?|fair value of|conviction|guarantee\w*|risk[- ]free"
    r"|sure thing|cannot (?:lose|fail)|can't (?:lose|fail)|certain to|bound to|no-brainer)\b"
    r"|\b(?:you|your|yours|yourself)\b"
    r"|\b(?:owners?|holders?|shareholders?|investors?|readers?)\b.{0,20}"
    r"\b(?:should|ought to|must|need to)\b"
    r"|\b(?:a|rated|strong|clear) (?:buy|sell|hold)\b|\ba must[- ](?:buy|own|have)\b"
    r"|\bmust-(?:buy|own)\b"
    r"|(?:^|[.:;,!] ?)(?:please |so |now |just )*(?:"
    r"(?:buy|sell|accumulate|avoid)(?: (?:the|this|these|it|them|its|more|now|on|at|before|into"
    r"|shares?|stocks?)\b|[.!]|$)|(?:short|rate) (?:the|this|these|it|them|its)\b)"
    r"|\b(?:certainly|surely|undoubtedly|inevitably|without (?:a )?doubt)\b",
    re.IGNORECASE,
)
# The challenger counts points and speaks of the bad half of a passage, and that is no figure.
_COUNT = r"(?:one|two|three|four|five|six|seven|eight|nine|ten)"
COUNTED = re.compile(
    r"(?<!by )(?<!fell )(?<!rose )(?<!lost )"
    rf"\b{_COUNT}(?: of (?:the |its |these |those )?{_COUNT})?"
    r" (?:of (?:the|its|these|those) )?(?:(?:other|main|weak|strong|first|last|remaining) )?"
    r"(?:points?|reasons?|conditions?|facts|sides|cases|arguments|answers|objections|risks"
    r"|movers|weaknesses|holds?|fails?|stands?|falls?)\b(?! of (?:margin|growth))"
    r"|\b(?:good|bad|better|worse|weak|weaker|strong|stronger|other) half\b"
    r"(?! of (?!(?:the|its|this|that|its own|the same) "
    r"(?:passage|sentence|fact|source|story|point|text|announcement)\b))",
    re.IGNORECASE,
)
# A view speaks of a company, never of its own check or the form of an answer.
OF_THE_CHECK = re.compile(
    r"\bfact[- ]?check\w*|\w_\w|\bthis (?:sentence|view|answer)\b"
    r"|\b(?:answer|reply|respond)\w* (?:that|true|false)\b",
    re.IGNORECASE,
)
# "On July 14", without a year, may be long ago.
AHEAD = re.compile(
    r"\b(?:will|shall|expects?|hopes?|plans?|intends?|scheduled|due|upcoming|payable"
    r"|(?:is|are) (?:to|expected|planned|set)|(?:is|are) (?:paid|held|published|released)"
    r"|decides?|begins?|starts?|opens?|ends?|expires?|holds?|publishes|reports|takes place)\b",
    re.IGNORECASE,
)
JUDGED: tuple[Part, ...] = ("answers", "verdict")


class NothingLeft(Exception):
    """A side of the idea, or what a short one waits for, has no fact left. So there is no card."""


def view_problem(text: str, part: Part = "case") -> ItemFinding | None:
    """What code has against a view. None: the fact checker gets it."""
    if not text or not text.isprintable() or len(text) > MOST_CHARACTERS:
        return "odd_text"
    if re.search(r"[{}<>\[\]]", text) or OF_THE_CHECK.search(text):
        return "odd_text"
    counted = COUNTED.sub("", text) if part in JUDGED else text
    if DIGITS.search(text) or WORD.search(counted) or FRACTION.search(counted):
        return "number"
    return "banned" if BANNED.search(text) else None


MOST_TESTS = 3


class Sorter:
    """Turns the answers of the writers into sentences with sources."""

    def __init__(
        self, plan: IdeaPlan, given: Mapping[str, Given], seen: Sequence[str], news: dict[str, int]
    ) -> None:
        self._plan, self._given, self._news = plan, given, news
        # Any other passage is a guess.
        self._places: dict[str, Place] = {name: given[name].place for name in seen}
        self.left_out = 0

    def fact(self, part: Part, point: int, one: Sentence) -> Item | None:
        """None: it does not fit its sources, or has none."""
        if named := ONLY_NAMED.fullmatch(one.text):
            if statement := self._plan.statements.get(named[1]):
                return Item(
                    part=part,
                    point=point,
                    kind="statement",
                    text=statement.text,
                    written=one.text,
                    sources=[IdeaSource(figure_id=at) for at in dict.fromkeys(statement.figures)],
                )
        if problem_with(one.text, one.passages, self._places, self._plan.figures):
            self.left_out += 1
            return None
        names = list(dict.fromkeys(one.passages))
        figures = [
            at for name in HANDLE.findall(one.text) for at in self._plan.figures[name].figures
        ]
        return Item(
            part=part,
            point=point,
            kind="fact",
            text=filled(one.text, self._plan.figures),
            written=one.text,
            passages=names,
            sources=[self._source(name) for name in names]
            + [IdeaSource(figure_id=at) for at in dict.fromkeys(figures)],
        )

    def _source(self, name: str) -> IdeaSource:
        given = self._given[name]
        if name[0] in self._news:
            return IdeaSource(announcement_id=given.text_id, passage=given.number)
        return IdeaSource(text_id=given.text_id, passage=given.number)

    def text_of(self, name: str) -> str:
        return self._given[name].place.text

    def view(self, part: Part, point: int, text: str) -> Item | None:
        if view_problem(text, part):
            self.left_out += bool(text)
            return None
        return Item(part=part, point=point, kind="view", text=text, written=text)

    def points(self, part: Part, points: Sequence[Point], first: int = 1) -> list[Item]:
        """Those with a fact left, numbered from `first` without a gap."""
        items: list[Item] = []
        at = first
        for one in points:
            facts = [new for fact in one.facts if (new := self.fact(part, at, fact))]
            if facts:
                view = self.view(part, at, one.view)
                items += [*facts, view] if view else facts
                at += 1
        return items


def drafted(case: Case, sorter: Sorter, plan: IdeaPlan, rules: Rules) -> Draft:
    """The analyst's answer after the check by code."""
    if not case.idea:
        items = sorter.points("reason", [case.reason])
        return Draft(
            idea=False,
            frame=case.frame,
            event_on=None,
            items=items,
            tests=[],
            left_out=sorter.left_out,
            problems=[],
        )
    problems: list[str] = []
    points = sorter.points("case", case.points)
    if not points:
        raise NothingLeft
    movers = sorter.points("movers", case.movers, first=points[-1].point + 1)
    title = sorter.view("title", 0, case.title)
    event: Item | None = None
    event_on = None
    if case.frame == "short":
        event = sorter.fact(
            "event", 0, Sentence(text=case.event.text, passages=case.event.passages)
        )
        why = event_problem(case.event, event, plan, sorter, rules)
        if why:
            problems.append(why)
            event = None
        else:
            event_on = day_of(case.event.on)
    tests: list[MadeTest] = []
    refused: list[str] = []
    for test in case.tests:
        result = made(test, plan.known, case.frame, plan.today, rules, event_on)
        if isinstance(result, str):
            refused.append(result)
        elif result not in tests:
            tests.append(result)
    if tests:  # one that code can check is enough
        sorter.left_out += len(refused) + len(tests[MOST_TESTS:])
        tests = tests[:MOST_TESTS]
    else:
        problems += refused or ["There is no test that code can check."]
    watch = [new for at, one in enumerate(case.watch, 1) if (new := sorter.view("watch", at, one))]
    return Draft(
        idea=True,
        frame=case.frame,
        event_on=event_on,
        items=[one for one in [title, event, *points, *movers, *watch] if one],
        tests=tests,
        left_out=sorter.left_out,
        problems=problems,
    )


def event_problem(
    event: Event, item: Item | None, plan: IdeaPlan, sorter: Sorter, rules: Rules
) -> str | None:
    """A short idea needs a day in the future that one of its passages names."""
    on, end = day_of(event.on), last_day("short", plan.today, rules)
    if item is None or not item.passages:
        return "The event does not stand in a passage in this form."
    if on is None or not plan.today < on <= end:
        return f"The event has no day after today and up to {end}, such as {end.isoformat()}."
    # The fact checker compares the sentence with the passage, so the day must stand in both.
    if not names_day(item.text, on):
        return f"The sentence of the event does not name its day, {on}, as one ahead."
    if not any(names_day(sorter.text_of(name), on) for name in item.passages):
        return f"No passage of the event names the day {on}."
    return None


def names_day(text: str, on: date) -> bool:
    """In one sentence, which names no other year alone, or no year and speaks of what is ahead."""
    for one in re.split(r"(?<=[.!?])\s+(?=[A-Z])", text):
        years = set(years_alone(one))
        right = str(on.year) in years if years else AHEAD.search(one)
        if right and (f"{on:%b}", str(on.day)) in dates_in(one):
            return True
    return False


def answered(ruling: Ruling, sorter: Sorter, draft: Draft) -> tuple[list[Item], Verdict]:
    """The challenger's words, and what the verdict is worth: one that says that a point fails, or
    leaves one out, does not let the idea stand without doubts."""
    points = {one.point for one in draft.items if one.part in ("case", "movers")}
    items: list[Item] = []
    given: dict[int, Answer] = {}
    for one in ruling.answers:
        if one.id.isdecimal() and int(one.id) in points - given.keys():
            given[int(one.id)] = one
    for at, answer in sorted(given.items()):
        item = sorter.view("answers", at, answer.why) or Item(
            part="answers", point=at, kind="view", text="", written=""
        )
        items.append(item.model_copy(update={"holds": answer.finding}))
    if why := sorter.view("verdict", 0, ruling.why):
        items.append(why)
    verdict = ruling.verdict
    complete = given.keys() == points
    if verdict == "stands" and not (complete and all(a.finding != "fails" for a in given.values())):
        verdict = "doubts"
    return items, verdict


def against_items(against: Against, sorter: Sorter) -> list[Item]:
    items = sorter.points("against", against.points)
    if not items:
        raise NothingLeft
    return items


# --- The fact checker


def facts_to_judge(items: Sequence[Item]) -> list[int]:
    """One without a passage holds only our figures, or is a sentence of ours."""
    return [at for at, one in enumerate(items) if one.kind == "fact" and one.passages]


def views_to_judge(items: Sequence[Item], facts: Mapping[int, Looked]) -> list[int]:
    return [
        at
        for at, one in enumerate(items)
        if one.kind == "view" and one.text and beside(one, items, facts)
    ]


def beside(view: Item, items: Sequence[Item], facts: Mapping[int, Looked]) -> list[Item]:
    """The facts that a view may speak of: those of its own point, or for the title, the
    conditions and the challenger's answers all of both sides. Only what stood."""
    standing = [one for at, one in enumerate(items) if one.kind != "view" and stood(at, facts)]
    if view.part in ("case", "movers", "against", "reason"):
        return [one for one in standing if (one.part, one.point) == (view.part, view.point)]
    return standing


def stood(at: int, looked: Mapping[int, Looked]) -> bool:
    return at not in looked or looked[at].finding == "supported"


def as_checked(item: Item) -> Checked:
    """For the question to the fact checker, which knows sentences of a file."""
    return Checked(
        section="business",
        text=item.text,
        sources=[],
        written=item.written,
        passages=item.passages,
    )


def looked_at(look: Look) -> Looked:
    why = "".join(one for one in look.why if one.isprintable())[:MOST_WHY]
    if look.order_or_promise:
        return Looked(finding="advice", why=why)
    if look.only_a_view and not any(one.strip() for one in look.added):
        return Looked(finding="supported")
    return Looked(finding="adds", why=why)


def all_looked(
    items: Sequence[Item], facts: Sequence[Looked], views: Sequence[Looked]
) -> dict[int, Looked]:
    """What was found on each sentence. It fails when an answer is missing."""
    found = dict(zip(facts_to_judge(items), facts, strict=True))
    found |= dict(zip(views_to_judge(items, found), views, strict=True))
    for at, one in enumerate(items):
        if one.kind == "view" and at not in found:
            found[at] = Looked(finding="no_fact" if one.text else "odd_text")
    return found


def must_stand(items: Sequence[Item], looked: Mapping[int, Looked], frame: str) -> None:
    """Both sides need a fact with a source, not only our sentence on the price, and a short idea
    its event."""
    parts = {one.part for at, one in enumerate(items) if one.kind == "fact" and stood(at, looked)}
    if not {"case", "against"} <= parts:
        raise NothingLeft
    if frame == "short" and any(one.part == "event" for one in items) and "event" not in parts:
        raise NothingLeft


def lost_points(items: Sequence[Item], looked: Mapping[int, Looked]) -> bool:
    """Whether a point of the case has no fact left. The challenger judged it with its facts, so
    an idea that lost one does not simply stand."""
    facts = {at: one for at, one in enumerate(items) if one.part == "case" and one.kind == "fact"}
    left = {one.point for at, one in facts.items() if stood(at, looked)}
    return left != {one.point for one in facts.values()}
