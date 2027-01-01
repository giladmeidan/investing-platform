"""Which sentences of the editor may stand. Pure.

The rules for numbers, periods, figures and advice are those of a company file (`agents/checks.py`).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import replace

from pydantic import BaseModel

from floor.agents.ask.checking import REASONS as OF_AN_ANSWER
from floor.agents.ask.checking import names_of, ticker_of, with_its_time
from floor.agents.ask.checking import problem_of as of_an_answer
from floor.agents.checks import HANDLE, Problem, filled
from floor.agents.fits import moment_problem, text_problem, years_around
from floor.agents.note.material import Found, Material
from floor.agents.note.periods import (
    Cited,
    Line,
    half_a_range,
    one_end_of,
    only_its_columns,
    opening_of,
    plainly,
    same_time,
    with_its_only_year,
)
from floor.agents.note.shapes import Said
from floor.agents.numbers import Place, said_in
from floor.agents.numbers import Said as InSentence
from floor.agents.shapes import Finding

REASONS: dict[str, str] = {
    **OF_AN_ANSWER,
    "whose": "It is about no company with news.",
    "market": "It speaks of how a price or a market moved, and its source does not.",
    "today": 'It gives a day in a word that is wrong tomorrow, such as "today".',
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
OLD_TOMORROW = re.compile(
    r"\b(?:today|yesterday|tomorrow|tonight|this (?:week|morning|evening))\b", re.IGNORECASE
)
# What a reader is told to do, beside the advice that no agent may give (`agents/checks.py`).
TO_THE_READER = re.compile(
    r"\b(?:owners?|holders?|investors?|shareholders?|readers?|you) (?:\w+ )?"
    r"(?:should|ought|may want|might want|can now)\b"
    # "Shareholders must approve the purchase" is news.
    r"|\b(?:owners?|holders?|investors?|shareholders?|readers?|you) (?:\w+ )?(?:must|need to)\b"
    r"(?! (?:still |first |also )?(?:approve|vote|agree|accept|consent))"
    r"|\b(?:good|right|best|great|bad|wrong) (?:time|moment|chance|opportunity) (?:to|for)\b"
    r"|\bnow is the (?:time|moment)\b"
    r"|^(?-i:Watch|Buy|Sell|Hold|Consider|Avoid|Keep|Add|Wait|Take)\b",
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
    problem: str | None = None  # the name of what code has against it
    first: str | None = None  # the sentence that stood here before the second try
    quotes: list[str] = []


def checked(said: Sequence[Said], material: Material, most: int) -> list[Checked]:
    """The first ones, each with what code has against it. Of two that say the same, one."""
    kept: list[Checked] = []
    for raw in said[:most]:
        # Marks that nobody sees say nothing. Of any other strange sign the check speaks.
        text = "".join(sign for sign in raw.text if unicodedata.category(sign) != "Cf").strip()
        ticker = ticker_of(raw.company, material.names) or raw.company
        one = raw.model_copy(update={"company": ticker, "text": text})
        problem = problem_of(one, material)
        if problem == "wrong_period" and (found := with_its_opening(one, material)):
            one, problem = found, None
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
            problem=problem,
        )
        same = [at for at, old in enumerate(kept) if (old.company, old.text) == (new.company, text)]
        if not same:
            kept.append(new)
        elif kept[same[0]].finding and not new.finding:
            kept[same[0]] = new
    return kept


def with_its_opening(one: Said, material: Material) -> Said | None:
    """The same sentence with the opening line of its release as a source, when that is all it
    lacks. The owner and the fact checker then see that line too."""
    for name in openings_of(one.passages, material):
        if name in one.passages:
            continue
        more = one.model_copy(update={"passages": [*one.passages, name]})
        if problem_of(more, material) is None:
            return more
    return None


def openings_of(passages: Sequence[str], material: Material) -> list[str]:
    """The passages that open the pages of these."""
    pages = {page_of(material.passages[name]) for name in passages if name in material.passages}
    return [
        name
        for name, held in material.passages.items()
        if page_of(held) in pages and not held.place.is_table and opening_of(held.place.text)
    ]


def page_of(item: Found) -> tuple[str, int, str]:
    return item.company, item.announcement_id, item.origin


def problem_of(one: Said, material: Material) -> Problem | str | None:
    """What a note may not say, and then all that an answer to a question may not say either."""
    if one.company not in material.names:
        return "whose"
    if not one.text or not one.text.isprintable():
        return "odd_text"
    if TO_THE_READER.search(one.text):
        return "advice"
    if OLD_TOMORROW.search(one.text):
        return "today"
    found = [material.passages[name] for name in one.passages if name in material.passages]
    said = " ".join(item.place.text for item in found if item.company == one.company)
    if OF_A_MARKET.search(one.text) and not OF_A_MARKET.search(said):
        return "market"
    if half_a_range(one.text, [item.place.text for item in found]):
        return "wrong_number"

    def of_one_time(said: InSentence, sentence: str, held: InSentence, line: str) -> bool:
        holding = [item for item in found if line in plainly(item.place.text)]
        # The same words can stand in two places. Then both must be of that time.
        return bool(holding) and all(
            same_time(
                said,
                sentence,
                held,
                line_of(item, line),
                on_its_page(item, found),
                on_other_pages(item, found, names_of(one.company, material.names[one.company])),
            )
            or is_of_the_only_year(said, sentence, held, line, item)
            for item in holding
        )

    text = plainly(one_end_of(one.text, [item.place.text for item in found]))
    plain = replace(
        material,
        passages={
            name: replace(item, place=for_the_check(item, material, text))
            for name, item in material.passages.items()
            if name in one.passages
        },
    )
    return of_an_answer(
        one.model_copy(update={"text": text}),
        plain,
        same_time=of_one_time,
    )


def for_the_check(item: Found, material: Material, sentence: str) -> Place:
    text = plainly(item.place.text)
    if item.place.is_table:
        if "attributable" not in sentence:  # else it matters whose part it is
            text = without_own_name(text, item.company, material.names[item.company])
        text = only_its_columns(text, said_in(sentence), sentence)
    return replace(item.place, text=text)


def without_own_name(table: str, ticker: str, name: str) -> str:
    """ "Net income attributable to Harbour Foods" without the name, which the sentence has anyway
    and which would pull each of its numbers to that row. Not when two rows are the same then."""
    words = rf" attributable to {names_of(ticker, name).pattern}"
    shorter = re.sub(words, "", table)
    titles = [line.split(" | ")[0].strip() for line in shorter.split("\n")]
    titles = [one.casefold() for one in titles if one]
    return shorter if len(titles) == len(set(titles)) else table


def is_of_the_only_year(
    said: InSentence, sentence: str, held: InSentence, line: str, item: Found
) -> bool:
    text = plainly(item.place.text)
    if (one := with_its_only_year(said, sentence, item.place.before, text)) is None:
        return False
    place = with_its_time(replace(item.place, text=text))
    start = place.text.index(line)
    problem = text_problem(one, held, years_around(place.text, start))
    return (problem or moment_problem(one, held, place.text, start)) is None


def line_of(item: Found, line: str) -> Line:
    text = plainly(item.place.text)
    return Line(line, text[: text.index(line)], item.number, item.over)


def on_its_page(item: Found, found: Sequence[Found]) -> list[Cited]:
    """Another page, such as the next exhibit, can be of another quarter."""
    return [
        Cited(one.number, plainly(one.place.text), one.over)
        for one in found
        if not one.place.is_table and page_of(one) == page_of(item)
    ]


def on_other_pages(item: Found, found: Sequence[Found], name: re.Pattern[str]) -> list[Cited]:
    """For a line under a title with the company's name. An exhibit can be about another one."""
    if not any(name.search(text) for _, text in item.over):
        return []
    return [
        Cited(one.number, plainly(one.place.text), one.over)
        for one in found
        if not one.place.is_table
        and page_of(one) != page_of(item)
        and (one.company, one.announcement_id) == (item.company, item.announcement_id)
    ]
