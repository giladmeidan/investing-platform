"""Which sentences of an answer may stand, and what is said of what the floor cannot see. Pure.

The rules for numbers, periods, figures and advice are those of a company file (`agents/checks.py`).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from pydantic import BaseModel

from floor.agents.ask.search import Material
from floor.agents.ask.shapes import Beyond, Said, Side
from floor.agents.checks import HANDLE, Problem, filled, is_advice, problem_with
from floor.agents.judging import CODE_SAYS
from floor.agents.shapes import Finding

REASONS: dict[str, str] = {
    **{str(name): said for name, said in CODE_SAYS.items()},
    "no_source": "It names no source for what it says.",
    "no_such_source": "It names a source that it was not given, or one of another company.",
    "too_many_sources": "It names too many sources to check it.",
    "advice": "It reads as advice about the shares, which the floor never gives.",
    "too_long": "It is too long to be one sentence.",
    "odd_text": "Its text is not usable.",
}
CANNOT: dict[Beyond, str] = {
    "news": "News. The app shows headlines on each company's page, but no agent may read them.",
    "prices": "Share prices, and what is worked out from them. They are on each company's page.",
    "forecasts": "What analysts, banks or anybody else expect. Only what a company itself says "
    "about its future can be found.",
    "ideas": "Ideas and how they did. The floor has none yet.",
    "other": "Things that do not stand in the reports, announcements or figures of your companies.",
}
MOST_NOT_FOUND = 4
MOST_NOTE = 120  # characters


class Checked(BaseModel):
    """A sentence after the check by code, and later after the fact checker."""

    company: str  # ticker
    side: Side
    text: str  # as the owner reads it
    written: str  # with {F1} for a figure of ours
    passages: list[str]
    figures: list[int]  # the stored ones that it rests on
    finding: Finding | None = None  # None: nothing speaks against it so far
    why: str = ""
    quotes: list[str] = []


def checked(said: Sequence[Said], material: Material, advice: bool, most: int) -> list[Checked]:
    """All of them, each with what code has against it. A sentence that says the same as one
    before is left out."""
    kept: list[Checked] = []
    for one in said[:most]:
        if one.company not in material.names or not one.text.isprintable() or not one.text:
            continue  # nobody could say whose it is, or read it
        problem = problem_of(one, material)
        handles = [name for name in HANDLE.findall(one.text) if name in material.figures]
        numbers = [number for name in handles for number in material.figures[name].figures]
        text = one.text if problem in ("no_such_source", "odd_text") else shown(one, material)
        new = Checked(
            company=one.company,
            side=one.side if advice else "none",
            text=text,
            written=one.text,
            passages=[name for name in dict.fromkeys(one.passages) if name in material.passages],
            figures=list(dict.fromkeys(numbers)),
            finding="by_code" if problem else None,
            why=REASONS[problem] if problem else "",
        )
        if all(new.text != other.text for other in kept):
            kept.append(new)
    return kept


def shown(one: Said, material: Material) -> str:
    return filled(one.text, material.figures)


def problem_of(one: Said, material: Material) -> Problem | None:
    """Its sources must all be of the company it is about, so that no figure or passage of one
    company is told of another."""
    places = {
        name: found.place
        for name, found in material.passages.items()
        if found.company == one.company
    }
    figures = {
        name: figure
        for name, figure in material.figures.items()
        if material.figure_of[name] == one.company
    }
    text = one.text
    if HANDLE.search(text):
        others = {name: said for name, said in material.names.items() if name != one.company}
        if any(calls(text, ticker, name) for ticker, name in others.items()):
            return "wrong_name"
        text = without_name(text, one.company, material.names[one.company])
    return problem_with(text, one.passages, places, figures)


def names_of(ticker: str, name: str) -> re.Pattern[str]:
    either = "|".join(re.escape(one) for one in sorted({ticker, name}, key=len, reverse=True))
    return re.compile(rf"(?<!\w)(?:{either})(?!\w)", re.IGNORECASE)


def calls(text: str, ticker: str, name: str) -> bool:
    return names_of(ticker, name).search(text) is not None


def without_name(text: str, ticker: str, name: str) -> str:
    """Beside our own figures the check allows only words it knows, so the name goes."""
    names = names_of(ticker, name).pattern
    text = re.sub(rf"{names}['\u2019]s?(?!\w)", "the company's", text, flags=re.IGNORECASE)
    return re.sub(names, "the company", text, flags=re.IGNORECASE)


def not_found(said: Sequence[str], asked: str) -> list[str]:
    """The writer's own words for what is missing. They pass no fact checker, so they may hold no
    number that the owner did not write, and no advice."""
    mine = set(re.findall(r"\d+", asked))
    kept = []
    for one in said:
        words = one.strip().rstrip(".")
        if not words or not words.isprintable() or len(words) > MOST_NOTE:
            continue
        if re.search(r"[<>{}\[\]]", words) or is_advice(words):
            continue
        if set(re.findall(r"\d+", words)) <= mine:
            kept.append(f"Not found in what was searched: {words}.")
    return list(dict.fromkeys(kept))[:MOST_NOT_FOUND]


def outside(said: Sequence[str], asked: str) -> list[str]:
    """Companies that are not on the list. A name counts only as the owner wrote it."""
    notes = [
        f"{one}. It is not on your list of companies."
        if one.strip() and one.casefold() in asked.casefold()
        else "A company that is not on your list."
        for one in said
    ]
    return list(dict.fromkeys(notes))


def beyond(said: Sequence[Beyond], words: Mapping[Beyond, str] = CANNOT) -> list[str]:
    return [words[one] for one in dict.fromkeys(said)]
