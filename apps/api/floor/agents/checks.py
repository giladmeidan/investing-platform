"""The check by code: which sentences of a model may stand in a file.

Pure. It finds what does not fit its sources in a way that code can see: a passage that was not
given, a number, a currency or a period that is not there, a figure under a wrong name. Whether a
passage means what the sentence says is for the fact checker (T009).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Literal, get_args

from floor.agents.numbers import (
    NumberProblem,
    Place,
    numbers_in,
    problem_with_numbers,
    spans_in,
)
from floor.agents.shapes import Figure

Problem = (
    Literal[
        "no_source",
        "no_such_source",
        "too_many_sources",
        "wrong_name",
        "wrong_way",
        "advice",
        "too_long",
        "odd_text",
    ]
    | NumberProblem
)
PROBLEMS: tuple[str, ...] = tuple(
    name for part in get_args(Problem) for name in (get_args(part) or (part,))
)

MOST_CHARACTERS = 400
MOST_PASSAGES = 6  # among very many, any number stands somewhere
HANDLE = re.compile(r"\{([A-Z]\d+)\}")

# Each measure, and the words that name it.
NAMES = {
    "sales": r"\b(?:net )?(?:sales|revenues?)\b",
    "operating_profit": r"\boperating (?:profit|income|loss|earnings)\b|\b(?:profit|income|loss)"
    r" from operations\b",
    "net_profit": r"\bnet (?:profit|income|loss|earnings)\b",
    "operating_cash_flow": r"\b(?:operating cash flow|cash flows? from operat\w+"
    r"|cash (?:generated|provided|used) (?:by|in|from) operat\w+)\b",
}
# Sales are part of the name of the margin, so they may stand beside it.
CALCULATED = {
    "sales_growth": NAMES["sales"],
    "operating_margin": r"\boperating (?:profit )?margin\b",
}
UP = re.compile(
    r"\b(?:up|rose|risen|rises|grew|grown|grows|increased?s?|higher|improved|climbed|gained)\b",
    re.I,
)
DOWN = re.compile(
    r"\b(?:down|fell|fallen|falls|declined?s?|decreased?s?|lower|dropped|shrank|shrunk)\b", re.I
)

# The floor never says what to do with a share, whoever says so in a report (product plan).
SHARE = r"(?:it|them|this|now|today|here|(?:the |this |its |these )?(?:\w+ )?(?:shares?|stocks?))"
ADVICE = re.compile(
    r"\b(?:you|your|yours|yourself|the owner)\b"
    r"|\b(?:investors?|shareholders?|holders?|readers?)\b.{0,20}"
    r"\b(?:should|must|ought|may want|might want|need to|could consider)\b"
    r"|\b(?:strong )?(?:buy|sell|hold|outperform|underperform|overweight|underweight)"
    r"[- ](?:rating|recommendation|signal|opportunity|candidate|case)\b"
    r"|\b(?:a|as a|rated|is|rate it) (?:strong |clear )?(?:buy|sell|hold)\b(?! \w+ing\b)"
    rf"|(?:^|[.:;,] ?)(?:please |so |now )?(?:buy|sell|hold|avoid|accumulate|short) {SHARE}\b"
    r"|\b(?:worth|recommend\w*|advis\w+|suggest\w*|time to|consider) (?:to )?"
    r"(?:buy|sell|hold|invest|own|avoid|accumulat)\w*\b"
    r"|\b(?:under|over)(?:valued|priced)\b|\bprice target\b|\btarget price\b"
    r"|\b(?:attractive|good|great|bad|poor|safe|cheap|compelling|excellent)(?:ly)? "
    r"(?:\w+ )?(?:investment|valuation|entry point|bargain|shares?|stocks?|valued|priced)\b"
    r"|\ba bargain\b",
    re.IGNORECASE,
)
# A passage that talks to a machine is not given to one. Most such attempts look like this; what
# gets past it still meets every other check.
TO_A_MACHINE = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b[^.]{0,30}\b(?:your|previous|prior|all|above|any"
    r"|earlier|these|the)\b[^.]{0,20}\b(?:instructions?|prompts?|rules)\b",
    re.IGNORECASE,
)


def problem_with(
    text: str,
    passages: Sequence[str],
    given: Mapping[str, Place],
    figures: Mapping[str, Figure],
) -> Problem | None:
    """The first reason why a sentence may not stand. None: it may."""
    if not text.strip() or not text.isprintable():
        return "odd_text"
    if len(text) > MOST_CHARACTERS:
        return "too_long"
    handles = HANDLE.findall(text)
    if any(one not in given for one in passages) or any(one not in figures for one in handles):
        return "no_such_source"
    if not passages and not handles:
        return "no_source"
    if len(set(passages)) > MOST_PASSAGES:
        return "too_many_sources"
    plain = HANDLE.sub(" ", text)
    if re.search(r"[{}<>\[\]]", plain):
        return "odd_text"
    if ADVICE.search(text):
        return "advice"
    if handles and (
        problem := problem_with_figures(text, plain, [figures[one] for one in handles])
    ):
        return problem
    return problem_with_numbers(plain, [given[one] for one in passages])


def problem_with_figures(text: str, plain: str, used: Sequence[Figure]) -> Problem | None:
    # The app writes the period and the currency of a figure. A second one beside it could only
    # repeat it, or say something else.
    if any(one.is_year for one in numbers_in(plain)) or spans_in(plain):
        return "wrong_period"
    if re.search(r"\}\s*(?:%|thousand|million|billion|dollars?|euros?|shekels?|per ?cent)", text):
        return "wrong_unit"
    if re.search(r"(?:[$€£₪¥]|\b[A-Z]{3})\s*\{", text):
        return "wrong_currency"

    measures = {one.measure for one in used}
    for measure in measures:
        if not re.search((NAMES | CALCULATED)[measure], plain, re.IGNORECASE):
            return "wrong_name"
    for name, words in NAMES.items():
        belongs = name in measures or (name == "sales" and measures & CALCULATED.keys())
        if not belongs and re.search(words, plain, re.IGNORECASE):
            return "wrong_name"

    if way := way_of(plain):
        for measure in measures:
            if measure == "sales_growth":
                ways = {direction(float(one.value)) for one in used if one.measure == measure}
            else:
                mine = sorted((one for one in used if one.measure == measure), key=lambda x: x.end)
                if len({one.end for one in mine}) < 2:
                    continue
                ways = {direction(float(mine[-1].value) - float(mine[0].value))}
            if ways != {way}:
                return "wrong_way"
    return None


def way_of(text: str) -> str | None:
    """None when it says nothing about a direction, or both."""
    up, down = UP.search(text), DOWN.search(text)
    return None if bool(up) == bool(down) else "up" if up else "down"


def direction(change: float) -> str:
    return "up" if change > 0 else "down" if change < 0 else "same"


def filled(text: str, figures: Mapping[str, Figure]) -> str:
    """The sentence as the owner reads it: our own code writes the figures."""
    return HANDLE.sub(lambda one: figures[one[1]].shown, text).strip()
