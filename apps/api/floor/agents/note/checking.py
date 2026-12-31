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
    "whose": "It is about no company with news.",
    "market": "It speaks of how a price or a market moved, and its source does not.",
}
# How a price or a market moved, and so also why. Not the company's own market, a number of
# shares, a dividend on them, or their repurchase.
PRICE = (
    r"(?:(?:share|stock) prices?|prices? of (?:\w+ ){0,4}?(?:shares?|stocks?)"
    r"|(?<!number of )(?<!number of its )(?<!market )(?<!repurchased )"
    r"(?:shares|stocks?(?! of )|equities)"
    r"|market (?:value|capitali[sz]ation)"
    r"|(?:(?:the|stock|equity|financial|share) )markets?(?! shares?)"
    r"|wall street|tel aviv(?: (?:stock )?exchange)?|s&p(?: 500)?|nasdaq|dow(?: jones)?|ta-?\d+"
    r"|index|indices|investors)"
)
# What a price does by itself. "Increased its dividend" is something else.
MOVES = (
    r"(?:rose|risen|rises?|rising|fell|fallen|falls?|falling|climb\w*|rall(?:y|ied|ies)|jump\w*"
    r"|surg\w+|soar\w*|slid|slides?|slump\w*|plung\w+|plummet\w*|tumbl\w+|sank|sinks?|drop\w*"
    r"|declin\w+|slipp?\w*|crash\w*|recover\w*|rebound\w*|react\w*|cheer\w*|welcom\w+"
    r"|punish\w*|worr(?:y|ied)|nervous\w*|sold off"
    r"|tank\w*|dump\w*|flock\w*|fled|weaken\w*|strengthen\w*"
    r"|(?:increased|decreased|advanced|gained|lost)(?! (?:its|the|their|our)\b)"
    r"|(?:was|were|is|are|went|ended|closed|traded|finished|moved|opened) (?:\S+ )?"
    r"(?:up|down|higher|lower))"
)
MOVE = (
    r"(?:rises?|falls?|jumps?|drops?|gains?|rally|declines?|slump|slide|surge|recovery|sell-?off)"
)
# Up to the next part of the sentence, where something else may rise.
BETWEEN = (
    r"(?:(?![,;:]|[.] (?-i:[A-Z])|\b(?:after|because|as|when|while|and|which|if|to|since|despite"
    r"|with|for|outstanding|that)\b).){0,60}?"
)
OF_A_MARKET = re.compile(
    rf"\b{PRICE}\b{BETWEEN}\b{MOVES}\b"
    rf"|\b{MOVE} (?:in|of) (?:\w+ ){{0,4}}?{PRICE}\b"
    r"|\b(?:sent|push\w+|lift\w+|drove|drives?|pull\w+|drag\w+|hurt|hit|boost\w*|mov\w+"
    r"|weigh\w* on)"
    rf" (?:[\w']+ ){{0,4}}?{PRICE}\b"
    r"|\btanked\b",
    re.IGNORECASE,
)
# What a reader is told to do, beside the advice that no agent may give (`agents/checks.py`).
TO_THE_READER = re.compile(
    r"\b(?:owners?|holders?|investors?|shareholders?|readers?|you) (?:\w+ )?"
    r"(?:should|must|ought|may want|might want|need to|can now)\b"
    r"|\b(?:good|right|best|great|bad|wrong) (?:time|moment|chance|opportunity) (?:to|for)\b"
    r"|\bnow is the (?:time|moment)\b"
    r"|^(?-i:Watch|Buy|Sell|Hold|Consider|Avoid|Keep|Add|Wait|Take)\b",
    re.IGNORECASE,
)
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
    if one.company not in material.names:
        return "whose"
    if not one.text or not one.text.isprintable():
        return "odd_text"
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
    if TO_THE_READER.search(text):
        return "advice"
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
