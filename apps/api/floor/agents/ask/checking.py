"""Which sentences of an answer may stand, and what is said of what the floor cannot see. Pure.

The rules for numbers, periods, figures and advice are those of a company file (`agents/checks.py`).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from datetime import date
from itertools import pairwise
from typing import Protocol

from pydantic import BaseModel

from floor.agents.ask.search import Material
from floor.agents.ask.shapes import Beyond, Said, Side
from floor.agents.checks import CLAUSES, HANDLE, Problem, filled, is_advice, problem_with
from floor.agents.fits import SameTime
from floor.agents.judging import CODE_SAYS
from floor.agents.numbers import DOWN, UP, Place
from floor.agents.shapes import Figure, Finding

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
    "ideas": "Ideas and how they did. Ask cannot read them yet.",
    "other": "Things that do not stand in the reports, announcements or figures of your companies.",
}
MOST_NOT_FOUND = 4
MOST_NOTE = 120  # characters
UNUSED = (
    "A part of what was written. It did not say which company of yours it was about, or the answer "
    "was too long."
)
A_PART = "A part of the question. Nothing about it was found in what was searched."
# A note may hold these beside the words of the question.
GLUE = set(
    "a an the its it their they that this and or of in on at for from to by with about what which"
    " who whom whose when where why how whether if many much number amount share is are was were be"
    " has have had do does did any each company company's".split()
)
# What may be left out of a company's name.
FORM = re.compile(
    r"(?:,? (?:Inc|Corp|Corporation|Co|Company|Ltd|Limited|plc|LLC|N\.?V|S\.?A|A/?S|AG|SE)\.?)+$",
    re.IGNORECASE,
)
# Words that say how far apart two figures are, in days.
APART = (
    (
        re.compile(r"\byear (?:before|earlier|prior|ago)\b|\bsame (?:period|quarter)\b", re.I),
        [range(350, 381)],
    ),
    (re.compile(r"\b(?:previous|prior)(?: \w+)? year\b", re.I), [range(350, 381)]),
    (re.compile(r"\bquarter (?:before|earlier|prior|ago)\b", re.I), [range(80, 101)]),
    # Only behind the older figure: "last year" can also be the time of the newer one.
    (re.compile(r"\}[^{}]*\blast(?: \w+)? year\b[^{}]*$", re.I), [range(350, 381)]),
    (re.compile(r"\}[^{}]*\blast(?: \w+)? quarter\b[^{}]*$", re.I), [range(80, 101)]),
    (re.compile(r"\b(?:previous|prior)(?: \w+)? quarter\b", re.I), [range(80, 101)]),
    (
        re.compile(r"\b(?:before|earlier|previous|prior)\b", re.I),
        [range(350, 381), range(80, 101)],
    ),
)
SAYS = re.compile(r"\b(?:was|were|is|are|be|been|being|has|have|had|made)\b", re.IGNORECASE)


class OneSaid(Protocol):
    """A sentence before the check, here or in a daily note."""

    @property
    def company(self) -> str: ...
    @property
    def text(self) -> str: ...
    @property
    def passages(self) -> Sequence[str]: ...


class OfACompany(Protocol):
    @property
    def company(self) -> str: ...
    @property
    def place(self) -> Place: ...


class Sources(Protocol):
    """What a writer was given."""

    names: dict[str, str]
    figures: dict[str, Figure]
    figure_of: dict[str, str]

    @property
    def passages(self) -> Mapping[str, OfACompany]: ...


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


def checked(
    said: Sequence[Said], material: Material, advice: bool, most: int
) -> tuple[list[Checked], int]:
    """All of them, each with what code has against it. A sentence that says the same of the same
    company as one before is left out, unless the one before did not stand. Then how many could
    not even be shown as refused, because nobody can say whose they are, or were too many."""
    kept: list[Checked] = []
    lost = len(said[most:])
    for raw in said[:most]:
        ticker = ticker_of(raw.company, material.names)
        # Marks that nobody sees say nothing. Of any other strange sign the check speaks.
        text = "".join(sign for sign in raw.text if unicodedata.category(sign) != "Cf").strip()
        if ticker is None or not text:
            lost += 1
            continue
        one = raw.model_copy(update={"company": ticker, "text": text})
        problem = problem_of(one, material)
        handles = [name for name in HANDLE.findall(one.text) if name in material.figures]
        numbers = [number for name in handles for number in material.figures[name].figures]
        text = one.text if problem in ("no_such_source", "odd_text") else shown(one, material)
        text = "".join(sign if sign.isprintable() else " " for sign in text)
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
        same = [at for at, old in enumerate(kept) if (old.company, old.text) == (new.company, text)]
        if not same:
            kept.append(new)
        elif kept[same[0]].finding and not new.finding:
            kept[same[0]] = new
    return kept, lost


def ticker_of(said: str, names: Mapping[str, str]) -> str | None:
    """The writer must give the ticker, and may give the name."""
    for ticker, name in names.items():
        if said.casefold() in (ticker.casefold(), name.casefold(), FORM.sub("", name).casefold()):
            return ticker
    return None


def silent(sentences: Sequence[Checked], material: Material) -> list[str]:
    """Asked about several companies, silence on one reads as "no". So it is said what it is."""
    spoken = {one.company for one in sentences}
    if len(material.names) < 2:
        return []
    quiet = [name for ticker, name in material.names.items() if ticker not in spoken]
    known = {one.company for one in material.passages.values()} | set(material.figure_of.values())
    without = [name for ticker, name in material.names.items() if ticker not in known]
    found = [name for name in quiet if name not in without]
    notes = []
    if without:
        notes.append(f"{', '.join(without)}. Nothing that fits was found in what is stored.")
    if found:
        notes.append(f"{', '.join(found)}. Not mentioned in the answer, which does not mean no.")
    return notes


def shown(one: Said, material: Material) -> str:
    return filled(one.text, material.figures)


def problem_of(
    one: OneSaid, material: Sources, same_time: SameTime | None = None
) -> Problem | None:
    """Its sources must all be of the company it is about, so that no figure or passage of one
    company is told of another."""
    places = {
        name: with_its_time(found.place)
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
        # Another company of the list may be named only when the passage itself names it, such as
        # a customer. Beside our own figures never.
        if ticker == one.company or not (called := names_of(ticker, name).search(text)):
            continue
        # A name can be a word too ("Target markets"). Then the passage has that word.
        stands = re.search(rf"(?<!\w){re.escape(called[0])}(?!\w)", said, re.IGNORECASE)
        if HANDLE.search(text) or not (stands or calls(said, ticker, name)):
            return "wrong_name"
    if HANDLE.search(text):
        text = without_name(text, one.company, material.names[one.company])
    if problem := problem_with(text, one.passages, places, figures, same_time):
        return problem
    used = [figures[name] for name in HANDLE.findall(text)]
    if used and not is_next(text, used):
        return "wrong_period"
    # No fact checker reads a sentence without a passage, so whatever it says needs a figure of its
    # own beside it.
    if not one.passages and any(
        not HANDLE.search(part) and says(part) for part in CLAUSES.split(text)
    ):
        return "wrong_way"
    return None


def with_its_time(place: Place) -> Place:
    """A text gets the heading above it only when that alone names its time (`search.py`). To the
    check it is then the first sentence."""
    if place.is_table or not place.before:
        return place
    return Place(f"{place.before.rstrip(' .:;')}. {place.text}")


def says(part: str) -> bool:
    """ "But growth slowed" does. "Sales", before "and net profit were {F1} and {F2}", does not."""
    part = re.sub(r"\bsales growth\b", " ", part, flags=re.IGNORECASE)
    return bool(SAYS.search(part) or UP.search(part) or DOWN.search(part))


def is_next(text: str, used: Sequence[Figure]) -> bool:
    """ "The year before" and "the quarter before": figures of one measure follow each other so."""
    for words, spans in APART:
        if not words.search(text):
            continue
        for measure in {one.measure for one in used}:
            ends = sorted({date.fromisoformat(one.end) for one in used if one.measure == measure})
            for earlier, later in pairwise(ends):
                if not any((later - earlier).days in span for span in spans):
                    return False
    return True


def names_of(ticker: str, name: str) -> re.Pattern[str]:
    """A ticker counts only as it is written, because some are words ("ON", "NET"). A name counts
    in capitals or not, but begins with one, unless it is written small itself, as "eBay"."""
    names = sorted({name, FORM.sub("", name)}, key=len, reverse=True)
    either = "|".join(re.escape(one) for one in names)
    return re.compile(rf"(?<!\w)(?:{re.escape(ticker)}|{either}|(?=[^a-z])(?i:{either}))(?!\w)")


def calls(text: str, ticker: str, name: str) -> bool:
    return names_of(ticker, name).search(text) is not None


def without_name(text: str, ticker: str, name: str) -> str:
    """Beside our own figures the check allows only words it knows, so the name goes."""
    names = names_of(ticker, name).pattern
    text = re.sub(rf"{names}['\u2019]s?(?!\w)", "the company's", text)
    return re.sub(names, "the company", text)


def not_found(said: Sequence[str], asked: str) -> list[str]:
    """The writer's words for what is missing. No fact checker reads them, so they may hold only
    words of the question itself. Of any other note only this is said: a part was not found."""
    mine = stems_of(asked)
    kept = []
    for one in said:
        words = one.strip().rstrip(".")
        if not words:
            continue
        is_plain = words.isprintable() and len(words) <= MOST_NOTE
        if is_plain and not re.search(r"[<>{}\[\]]", words) and not is_advice(words):
            if stems_of(words) <= mine:
                kept.append(f"Not found in what was searched: {words}.")
                continue
        kept.append(A_PART)
    return list(dict.fromkeys(kept))[:MOST_NOT_FOUND]


def stems_of(text: str) -> set[str]:
    words = re.findall(r"\w+(?:[.,]\d+)*(?:['\u2019]s)?", text.casefold())
    return {re.sub(r"(?:['\u2019]s|ing|ed|es|s|e)$", "", one) for one in words if one not in GLUE}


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
