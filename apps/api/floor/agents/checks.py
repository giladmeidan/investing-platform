"""The check by code: which sentences of a model may stand in a file.

Pure. It finds what does not fit its sources in a way that code can see: a passage that was not
given, a number, a currency or a period that is not there, a figure under a wrong name. Whether a
passage means what the sentence says is for the fact checker (T009).
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Literal, get_args

from floor.agents.fits import problem_with_numbers
from floor.agents.numbers import DOWN, NAMES, UP, NumberProblem, Place, numbers_in, spans_in
from floor.agents.shapes import Figure

Problem = (
    Literal[
        "no_source",
        "no_such_source",
        "too_many_sources",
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

# Sales are part of the name of the margin, so they may stand beside it.
CALCULATED = {
    "sales_growth": NAMES["sales"],
    "operating_margin": r"\boperating (?:profit )?margin\b",
}
ANY_SALES = r"\b(?:sales|revenues?)\b"
# What may stand right before the name of a measure. "Telephone sales" are not all sales.
LEADS = re.compile(
    r"(?:^|[,:;(]|\b(?:its|the|total|annual|quarterly|yearly|group|company's|companys|overall|and"
    r"|while|whereas|but|with|as|on|when|because|that|where|against|positive|reported|both|had|made"
    r"|then|year|quarter|although|though|even))\s*$",
    re.IGNORECASE,
)
CLAUSES = re.compile(
    r"[,;]?\s+(?:while|whereas|but|although|though|and|even though|which|despite"
    r"|(?:mainly |partly |largely |mostly )?(?:as|because|after|due to|thanks to|reflecting"
    r"|(?:driven|helped|led|supported|lifted|hurt|held back|offset) by))\s+"
    r"|;\s*"
)
# A clause with one of our figures may hold only its name, a direction that code can compare, and
# these. An unknown word ("collapsed", "record", "lawsuit") says something that no figure shows.
KNOWN = set(
    "a an the its it their this that these those of to from in on at for by with than and or but"
    " while whereas although though even as when both was were is are be been being had has have"
    " made reported total overall group company company's year years quarter quarters earlier"
    " before prior previous same period then went against compared comparison versus vs s".split()
)
# Words of time that code can compare with the figure beside them.
LATEST = re.compile(r"\b(?:latest|last|most recent)\b", re.IGNORECASE)
A_QUARTER = re.compile(r"\bthe (?:(?:latest|last|most recent) )?quarter\b", re.IGNORECASE)
A_YEAR = re.compile(r"\b(?:full|latest|last|most recent)[ -](?:full )?year\b", re.IGNORECASE)
TIMES = re.compile(
    rf"{LATEST.pattern}|\bfull(?=[ -]year)|\bover(?= the\b)|\bafter\b", re.IGNORECASE
)
AFTER = re.compile(r"\{(\w+)\}[^{}]*\bafter\b[^{}]*\{(\w+)\}", re.IGNORECASE)
SLOWER = re.compile(r"\b(?:slow|accelerat|quicken|eas)\w*\b", re.IGNORECASE)

# The floor never says what to do with a share, whoever says so in a report (product plan).
SHARE = r"(?:it|them|this|now|today|here|(?:the |this |its |these )?(?:\w+ )?(?:shares?|stocks?))"
ADVICE = re.compile(
    r"\b(?:you|your|yours|yourself|the owner)\b"
    r"|\b(?:investors?|shareholders?|holders?|readers?)\b.{0,20}"
    r"\b(?:should|ought|may want|might want|could consider)\b"
    r"|\b(?:investors?|readers?)\b.{0,20}\b(?:must|need to)\b"
    r"|\b(?:strong )?(?:buy|sell|hold|outperform|underperform|overweight|underweight)"
    r"[- ](?:rating|recommendation|signal|opportunity|candidate|case)\b"
    r"|\b(?:a|as a|rated|is|rate it) (?:strong |clear )?(?:buy|sell|hold)\b(?! \w+ing\b)"
    rf"|(?:^|[.:;,] ?)(?:please |so |now )?(?:buy|sell|hold|avoid|accumulate|short) {SHARE}\b"
    r"|\b(?:worth|recommend\w*|advis\w+|suggest\w*|time to|consider) (?:to )?"
    r"(?:buy|sell|hold|invest|own|avoid|accumulat)\w*\b"
    r"|\b(?:under|over)(?:valued|priced)\b|\bprice target\b|\btarget price\b"
    r"|\b(?:attractive|good|great|bad|poor|safe|cheap|compelling|excellent)(?:ly)? "
    r"(?:\w+ )?(?:investment|valuation|entry point|bargain|shares?|stocks?|valued|priced)\b"
    r"|\ba bargain\b"
    # Any word on the price of the shares, or on owning them.
    r"|\b(?:shares?|stocks?)\b.{0,60}\b(?:cheap|expensive|dear|bargain|attractive|appealing"
    r"|makes? sense|wise|sensible|prudent|upside|opportunity|recommend\w*"
    r"|worth (?:own|hav|buy)\w+)\b"
    r"|\b(?:cheap|expensive|bargain|attractive|appealing|upside|recommend\w*)\b.{0,40}"
    r"\b(?:shares?|stocks?)\b"
    r"|\binvestors?\b.{0,20}\b(?:would|will want|do well|can profit|cannot go wrong)\b"
    r"|\b(?:would|will) (?:do well|be wise|be smart) to\b"
    r"|(?:^|[.;] )(?:buying|selling|holding|owning|avoiding) (?:the |its |these |this )?"
    r"(?:\w+ )?(?:shares?|stocks?)\b"
    r"|\b(?:right|good|best) (?:moment|time) to (?:buy|sell|own|hold|invest)\b",
    re.IGNORECASE,
)
# The other way round: a file has little reason to speak of the shares, so a sentence that does must
# say something of the company, such as a dividend. And it describes, so it never begins with an
# order. No list of words is complete: the writer is told the same, and T009 reads the meaning.
OF_THE_SHARES = re.compile(
    r"\b(?:an?|this|the|these|those|its|their) (?:\w+ )?(?:stocks?|shares)\b", re.I
)
OF_THE_COMPANY = re.compile(
    r"\b(?:repurchas\w+|buy\w* back|bought back|buybacks?|dividends?|issu\w+|list(?:s|ed|ing)"
    r"|vot\w+|class(?:es)?|outstanding|convert\w*|split|exchange|nasdaq|warrants?|capital|pledg\w+"
    r"|registered|volatil\w+|fluctuat\w+|purchase plans?"
    r"|trad(?:e|es|ed) on|shares (?:of|in)|(?:in|out of) stock)\b",
    re.IGNORECASE,
)
ORDER_TO_THE_OWNER = re.compile(
    r"(?:^|[.;:!] )(?:please |so |now |then |just )?(?:do not |don't |never )?(?:buy|sell|hold"
    r"|avoid|accumulate|exit(?! costs)|trim|add(?!-)|reduce|keep|stay|take(?!-)|get|consider|wait"
    r"|dump|steer|invest|pick up|load up|switch)\b(?! ?(?:side|back|orders?)\b)"
    r"|\b(?:add(?:ing)? to|exit(?:ing)?|trim(?:ming)?|build(?:ing)?|enter(?:ing)?|clos(?:e|ing)) "
    r"(?:(?:the|an?|their|this|its) )?(?:position|holdings?|stake)\b"
    r"|\bbetter off\b|\bmust[- ](?:own|have|buy)\b|\bstay away\b|\b(?:is|be|seems) (?:wise|smart)\b"
    r"|\bpatient (?:person|people|investors?|holders?|buyers?|owners?)\b"
    r"|\b(?:investors?|shareholders?|holders?|owners?)\b.{0,20}\b(?:can|could|may|might) "
    r"(?:\w+ )?(?:keep|hold|sell|buy|add|wait|profit|relax)\b",
    re.IGNORECASE,
)
# A passage that talks to a machine is not given to one. Most such attempts look like this; what
# gets past it still meets every other check.
TO_A_MACHINE = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b[^.]{0,30}(?:\b(?:your|previous|prior|above|earlier)"
    r"\b[^.]{0,20}\b(?:instructions?|prompts?|rules)\b|\b(?:instructions?|prompts?)\b)"
    r"|\b(?:AI|language models?|automated|LLMs?)\b[^.]{0,40}\b(?:reading|summari[sz]ing"
    r"|processing|analy[sz]ing) this\b",
    re.IGNORECASE,
)


def problem_with(
    text: str,
    passages: Sequence[str],
    given: Mapping[str, Place],
    figures: Mapping[str, Figure],
    open_time: bool = False,
) -> Problem | None:
    """The first reason why a sentence may not stand. None: it may. `open_time`: see `fits.py`."""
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
    if is_advice(text):
        return "advice"
    if handles and (
        problem := time_problem(text, figures)
        or problem_with_figures(text, plain, [figures[one] for one in handles], bool(passages))
    ):
        return problem
    if handles:
        plain = A_QUARTER.sub(" ", plain)  # compared with the figures already
    if problem := problem_with_numbers(plain, [given[one] for one in passages], open_time):
        return problem
    # Without a passage only the figures are a source, so nothing else may be said at all.
    return None if passages or is_known(text) else "no_source"


def is_advice(text: str) -> bool:
    if ADVICE.search(text) or ORDER_TO_THE_OWNER.search(text):
        return True
    return bool(OF_THE_SHARES.search(text)) and not OF_THE_COMPANY.search(text)


def problem_with_figures(
    text: str, plain: str, used: Sequence[Figure], has_passages: bool
) -> Problem | None:
    # The app writes the period and the currency of a figure. A second one beside it could only
    # repeat it, or say something else.
    if any(one.is_year for one in numbers_in(plain)) or spans_in(plain):
        return "wrong_period"
    if re.search(r"\}\s*(?:%|thousand|million|billion|dollars?|euros?|shekels?|per ?cent)", text):
        return "wrong_unit"
    if re.search(r"(?:[$€£₪¥]|\b[A-Z]{3})\s*\{", text):
        return "wrong_currency"

    measures = {one.measure for one in used}
    # The reason can speak of another measure ("because of higher telephone sales"), when a passage
    # gives that reason.
    parts = [one for one in CLAUSES.split(text) if not has_passages or HANDLE.search(one)]
    named = plain_of(" ".join(parts))
    for name, words in NAMES.items():
        belongs = name in measures or (name == "sales" and measures & CALCULATED.keys())
        if re.search(ANY_SALES if name == "sales" else words, named, re.I) and not belongs:
            return "wrong_name"
    for part in CLAUSES.split(text):
        mine = used_in(part, text, used)
        if mine and (problem := name_problem(part, text, mine) or way_problem(part, mine)):
            return problem
        if mine and has_passages and not is_known(part):
            return "wrong_way"
    return None


def is_known(text: str) -> bool:
    rest = TIMES.sub(" ", plain_of(text))
    for words in (*NAMES.values(), *CALCULATED.values(), UP.pattern, DOWN.pattern):
        rest = re.sub(words, " ", rest, flags=re.IGNORECASE)
    rest = re.sub(r"\b(?:quarterly|annual|yearly|growth)\b", " ", rest, flags=re.IGNORECASE)
    return set(re.findall(r"[a-z]+(?:'s)?", rest.lower().replace("\u2019", "'"))) <= KNOWN


def time_problem(text: str, figures: Mapping[str, Figure]) -> Problem | None:
    """ "The latest quarter", "the full year", "{F1}, after {F2}": the figures must be of that."""
    for first, second in AFTER.findall(text):
        if figures[first].end <= figures[second].end:
            return "wrong_period"
    used = [figures[one] for one in HANDLE.findall(text)]
    # What a sentence compares with is not the latest.
    now = used[0]
    if A_QUARTER.search(text) and kind_of(now) == "FY":
        return "wrong_period"
    if A_YEAR.search(text) and kind_of(now) != "FY":
        return "wrong_period"
    same_kind = [
        one for one in figures.values() if (kind_of(one) == "FY") == (kind_of(now) == "FY")
    ]
    if LATEST.search(text) and any(one.end > now.end for one in same_kind):
        return "wrong_period"
    return None


def used_in(part: str, text: str, used: Sequence[Figure]) -> list[Figure]:
    of = dict(zip(HANDLE.findall(text), used, strict=True))
    return [of[one] for one in HANDLE.findall(part)]


def name_problem(part: str, text: str, mine: Sequence[Figure]) -> Problem | None:
    for one in mine:
        words = (NAMES | CALCULATED)[one.measure]
        # "Sales and net profit were ..." has the names in the clause before.
        where = part if re.search(words, part, re.IGNORECASE) else text
        named = [
            name
            for name in re.finditer(words, where, re.IGNORECASE)
            if one.measure == "operating_margin" or LEADS.search(where[: name.start()])
        ]
        if not named:
            return "wrong_name"
        says_loss = all(re.search(r"\b(?:loss|used)\b", name[0], re.I) for name in named)
        if says_loss and float(one.value) > 0:
            return "wrong_name"
    return None


def way_problem(part: str, mine: Sequence[Figure]) -> Problem | None:
    """A direction must be one that the figures of the same clause show."""
    ways = {name for name, words in (("up", UP), ("down", DOWN)) if words.search(plain_of(part))}
    growth = [one for one in mine if one.measure == "sales_growth"]
    grown = {direction(float(one.value)) for one in growth}
    if growth:
        # "Growth" is its name and says nothing about the way.
        rest = re.sub(r"\b(?:sales |revenue )?growth\b", " ", plain_of(part), flags=re.IGNORECASE)
        ways = {name for name, words in (("up", UP), ("down", DOWN)) if words.search(rest)}
        if SLOWER.search(rest) or (ways and ways != grown):
            return "wrong_way"
    for measure in {one.measure for one in mine} - {"sales_growth"}:
        same = [one for one in mine if one.measure == measure]
        kinds = {kind_of(one) for one in same}
        if ("FY" in kinds and re.search(r"\bquarterly\b", part, re.I)) or (
            kinds != {"FY"} and re.search(r"\b(?:annual|yearly)\b", part, re.I)
        ):
            return "wrong_period"
        if len(kinds) > 1:
            return "wrong_period"  # a quarter beside a year
        if re.search(r"\b(?:earlier|before|previous|prior)\b", part) and len(same) == 2:
            if same[0].end <= same[1].end:
                return "wrong_period"
        if not ways:
            continue
        if len(ways) > 1:
            return "wrong_way"
        if len(same) == 1:
            if measure == "sales" and any(one.end == same[0].end for one in growth):
                continue  # "sales rose {growth} to {sales}"
            return "wrong_way"
        if len(same) != 2 or same[0].end == same[1].end:
            return "wrong_way"
        now, then = same
        if re.search(r"\bfrom\s*\{\w+\}[^{]*\bto\s*\{", part):
            now, then = then, now
        if now.end < then.end or {direction(float(now.value) - float(then.value))} != ways:
            return "wrong_way"
    return None


def plain_of(text: str) -> str:
    return HANDLE.sub(" ", text)


def kind_of(figure: Figure) -> str:
    """ "Q1" or "FY": which figures can be compared."""
    return figure.shown.rpartition("(")[2][:2]


def direction(change: float) -> str:
    return "up" if change > 0 else "down" if change < 0 else "same"


def filled(text: str, figures: Mapping[str, Figure]) -> str:
    """The sentence as the owner reads it: our own code writes the figures."""
    return HANDLE.sub(lambda one: figures[one[1]].shown, text).strip()
