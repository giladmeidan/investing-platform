"""Which sentences of the editor may stand. Pure.

The rules for numbers, periods, figures and advice are those of a company file (`agents/checks.py`).
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from pydantic import BaseModel

from floor.agents.checks import CLAUSES, HANDLE, Problem, filled, problem_with
from floor.agents.judging import CODE_SAYS
from floor.agents.note.material import Material
from floor.agents.note.shapes import Said
from floor.agents.numbers import DOWN, UP
from floor.agents.shapes import Finding

REASONS: dict[str, str] = {
    **{str(name): said for name, said in CODE_SAYS.items()},
    "no_source": "It names no source for what it says.",
    "no_such_source": "It names a source that it was not given, or one of another company.",
    "too_many_sources": "It names too many sources to check it.",
    "advice": "It reads as advice about the shares, which the floor never gives.",
    "too_long": "It is too long to be one sentence.",
    "odd_text": "Its text is not usable.",
    "market": "It speaks of how a price or a market moved, and its source does not.",
}
# How a price or a market moved, and so also why. "Market share" and "the market for lamps" are
# about the company's business.
MARKET = (
    r"(?:(?:share|stock) prices?|(?<!market )(?:shares|stocks?)"
    r"|(?:the|stock|equity|financial) markets?"
    r"(?! (?:shares?|for|in|of|position|leader\w*|size|segments?))|markets|wall street|tel aviv"
    r"|s&p(?: 500)?|nasdaq|dow jones|ta-?\d+|index|indices|investors)"
)
MOVED = (
    rf"(?:{UP.pattern}|{DOWN.pattern}|\b(?:rall(?:y|ied)|jump\w*|surg\w+|soar\w*|slid\w*|slump\w*"
    r"|plung\w+|tumbl\w+|sank|sink\w*|react\w*|sell-?off|cheer\w*|welcom\w+|punish\w*|worr(?:y|ied)"
    r"|nervous\w*|closed (?:higher|lower))\b)"
)
OF_A_MARKET = re.compile(rf"\b{MARKET}\b.{{0,80}}?{MOVED}|{MOVED}.{{0,40}}?\b{MARKET}\b", re.I)
# What may be left out of a company's name.
FORM = re.compile(
    r"(?:,? (?:Inc|Corp|Corporation|Co|Company|Ltd|Limited|plc|LLC|N\.?V|S\.?A|A/?S|AG|SE)\.?)+$",
    re.IGNORECASE,
)


class Checked(BaseModel):
    """A sentence after the check by code, and later after the fact checker."""

    company: str  # ticker
    text: str  # as the owner reads it
    written: str  # with {F1} for a figure of ours
    passages: list[str]
    figures: list[int]  # the stored ones that it rests on
    finding: Finding | None = None  # None: nothing speaks against it so far
    why: str = ""
    quotes: list[str] = []


def checked(said: Sequence[Said], material: Material, most: int) -> list[Checked]:
    """The first ones, each with what code has against it. Of two that say the same, one."""
    kept: list[Checked] = []
    for one in said[:most]:
        if one.company not in material.names or not one.text.isprintable() or not one.text:
            continue  # nobody could say whose it is, or read it
        problem = problem_of(one, material)
        handles = [name for name in HANDLE.findall(one.text) if name in material.figures]
        numbers = [number for name in handles for number in material.figures[name].figures]
        has_all = problem not in ("no_such_source", "odd_text")
        text = filled(one.text, material.figures) if has_all else one.text
        new = Checked(
            company=one.company,
            text=text,
            written=one.text,
            passages=[name for name in dict.fromkeys(one.passages) if name in material.passages],
            figures=list(dict.fromkeys(numbers)),
            finding="by_code" if problem else None,
            why=REASONS[problem] if problem else "",
        )
        same = [at for at, old in enumerate(kept) if (old.company, old.text) == (new.company, text)]
        if not same:
            kept.append(new)
        elif kept[same[0]].finding and not new.finding:
            kept[same[0]] = new
    return kept


def problem_of(one: Said, material: Material) -> Problem | str | None:
    """All its sources must be of the company it is about."""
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
    own = [places[name] for name in one.passages if name in places]
    said = " ".join(f"{place.before} {place.text}" for place in own)
    for ticker, name in material.names.items():
        # Another company of the list may be named only when the passage itself names it.
        if ticker != one.company and calls(text, ticker, name):
            if HANDLE.search(text) or not calls(said, ticker, name):
                return "wrong_name"
    if OF_A_MARKET.search(text) and not OF_A_MARKET.search(said):
        return "market"
    if HANDLE.search(text):
        text = without_name(text, one.company, material.names[one.company])
    if problem := problem_with(text, one.passages, places, figures):
        return problem
    # No fact checker reads a sentence without a passage, so a direction needs a figure beside it.
    if not one.passages and any(
        not HANDLE.search(part) and moves(part) for part in CLAUSES.split(text)
    ):
        return "wrong_way"
    return None


def moves(part: str) -> bool:
    part = re.sub(r"\bsales growth\b", " ", part, flags=re.IGNORECASE)
    return bool(UP.search(part) or DOWN.search(part))


def names_of(ticker: str, name: str) -> re.Pattern[str]:
    """A ticker counts only as it is written, because some are words ("ON", "NET"). A name counts
    in capitals or not, but begins with one."""
    names = sorted({name, FORM.sub("", name)}, key=len, reverse=True)
    either = "|".join(re.escape(one) for one in names)
    return re.compile(rf"(?<!\w)(?:{re.escape(ticker)}|(?=[^a-z])(?i:{either}))(?!\w)")


def calls(text: str, ticker: str, name: str) -> bool:
    return names_of(ticker, name).search(text) is not None


def without_name(text: str, ticker: str, name: str) -> str:
    """Beside our own figures the check allows only words it knows, so the name goes."""
    names = names_of(ticker, name).pattern
    text = re.sub(rf"{names}['\u2019]s?(?!\w)", "the company's", text)
    return re.sub(names, "the company", text)
