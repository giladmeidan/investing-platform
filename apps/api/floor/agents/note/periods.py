"""Of when an amount of a press release is. Pure.

A release names its quarter once, in its opening line, and gives the amounts in lines of their own.
The check of numbers (`agents/fits.py`) wants both in one passage, and takes out nearly every true
sentence on results. Here code proves the time over two passages that the sentence names. What it
cannot prove stays refused.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from floor.agents.numbers import (
    MONTH,
    SPAN,
    YEAR_BEFORE,
    Moment,
    Said,
    moments_in,
    numbers_in,
    same_moment,
    spans_in,
    years_alone,
)

# "Third quarter of fiscal year 2026, ended August 4, 2026", also "fiscal 2026 third quarter".
PERIOD = re.compile(
    rf"(?:\b(?:fiscal (?:year )?)?(?:19|20)\d\d )?{SPAN.pattern}"
    rf"(?:[\s,()]|\b(?:of|the|for|fiscal|year|quarter|ended|ending|{MONTH}|\d{{1,2}}"
    r"|(?:19|20)\d\d)(?![\w%]))*",
    re.IGNORECASE,
)
MOST_LABEL = 120  # characters
OPENS = re.compile(r"\b(?:announc|report)\w*\b.{0,80}\bresults\b", re.IGNORECASE)
# Beside a quarter, a release can also be about a longer time. Then its lines can be of either.
LONGER = re.compile(
    r"\b(?:full|whole|entire)[- ](?:fiscal )?year\b|\bannual\b|\byears? (?:ended|ending)\b"
    r"|\byear[- ]to[- ]date\b|\b(?:six|nine|twelve)[- ]months?\b|\bhalf\b"
    r"|\b(?:and|&) (?:the )?(?:fiscal )?(?:year|(?:19|20)\d\d)\b",
    re.IGNORECASE,
)
# From here on another time is spoken of. "Revenue from Spain" compares nothing.
AGAINST = re.compile(
    r"\b(?:compar\w+|versus|vs|against|than|relative to"
    r"|(?:from|after|over|above|below)(?= (?:[A-Z]{0,3}[$€£₪¥]?\s?\d|an? (?:year|loss|profit)\b"
    r"|(?:the )?(?:prior|previous|same|preceding|year)\b|last year\b)))\b",
    re.IGNORECASE,
)
NEXT_PART = re.compile(r", (?:and|while|with|but)\b|;")
YEAR_ON_YEAR = re.compile(r"\byear[- ](?:over|on)[- ]year\b|\byoy\b", re.IGNORECASE)
A_YEAR_BEFORE = re.compile(rf"(?:{YEAR_BEFORE.pattern})(?:[- ](?:period|quarter))?", re.IGNORECASE)
BASIS = re.compile(
    r"\b(?:from|over|compared (?:with|to)|against|versus) (?:(?:a|one) year (?:earlier|ago|before)"
    r"|the (?:same|year[- ]earlier) (?:period|quarter)(?: of (?:the )?(?:last|previous|prior)"
    r"(?: fiscal)? year| (?:a|one) year (?:earlier|ago|before)| last year)?"
    r"|the (?:prior|previous)[- ]year(?: (?:period|quarter))?)\b",
    re.IGNORECASE,
)
THE_QUARTER = re.compile(
    r"\b(?:for|in|during) the (?:reported )?quarter\b(?! (?:of|ended|ending|before|earlier|ago))",
    re.IGNORECASE,
)
# A word on any other time, or on no time that has been.
OTHER_TIME = re.compile(
    r"\b(?:last|latest|prior|previous\w*|preceding|earlier|ago|before|former\w*|annual\w*|years?"
    r"|yearly|quarter\w*|months?|monthly|weeks?|weekly|days?|daily|half|season\w*|spring|summer"
    r"|autumn|winter|to[- ]date|cumulative\w*|trailing|next|coming|upcoming|future|later|since"
    r"|until|now|today|currently|sequential\w*|recent\w*|history|historic\w*"
    r"|then|once|already|decades?|periods?|[YTL]T[DM]|run[- ]rate"
    r"|FY\w*|[QH][1-4]\w*|[1-4][QH]\w*)\b",
    re.IGNORECASE,
)
NOT_YET = re.compile(
    r"\b(?:expect\w*|will|would|could|should|may|might|forecast\w*|guid\w+|outlook|project\w*"
    r"|target\w*|plan\w*|anticipat\w*|estimat\w*|aim\w*|goals?|on track|within reach"
    r"|potential\w*|pro forma|if)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Times:
    years: frozenset[str]
    spans: frozenset[str]
    moments: frozenset[Moment]

    def __bool__(self) -> bool:
        return bool(self.years or self.spans or self.moments)


def times_in(text: str) -> Times:
    return Times(
        frozenset(years_alone(text)),
        frozenset(spans_in(text)),
        frozenset(one for _, one in moments_in(text)),
    )


def periods_in(text: str) -> list[Times]:
    """Each part of a year that is named together with its year."""
    found = [times_in(one[0]) for one in PERIOD.finditer(text)]
    return [one for one in found if one.years]


def opening_of(text: str) -> Times | None:
    """What a release is about, when that is one quarter and nothing else."""
    found = periods_in(text)
    if not OPENS.search(text) or LONGER.search(text) or len(found) != 1:
        return None
    return found[0] if len(SPAN.findall(text)) <= len(found[0].spans) + 1 else None


def covers(whole: Times, part: Times) -> bool:
    """Whether everything that a part names belongs to this one period."""
    spans = part.spans - whole.spans
    # "The quarter ended June 30" for the second quarter, when the day is there too.
    if spans == {"three months"} and part.moments and all_quarters(whole):
        spans = frozenset()
    return (
        part.years <= whole.years
        and not spans
        and all(any(same_moment(one, other) for other in whole.moments) for one in part.moments)
    )


def all_quarters(times: Times) -> bool:
    return all(one == "three months" or one.endswith("quarter") for one in times.spans)


def parts_of(text: str) -> list[tuple[int, int, bool]]:
    """A sentence in pieces. True: what the rest is compared with."""
    pieces, at = [], 0
    while against := AGAINST.search(text, at):
        behind = NEXT_PART.search(text, against.end())
        end = behind.start() if behind else len(text)
        pieces += [(at, against.start(), False), (against.start(), end, True)]
        at = end
    return [*pieces, (at, len(text), False)]


def is_compared(text: str, at: int) -> bool:
    return any(begin <= at < end and compared for begin, end, compared in parts_of(text))


def rest_of(text: str) -> str:
    """Without what it is compared with."""
    return " | ".join(text[begin:end] for begin, end, compared in parts_of(text) if not compared)


@dataclass(frozen=True)
class Cited:
    number: int  # in its page
    text: str
    over: tuple[tuple[int, str], ...] = ()


@dataclass(frozen=True)
class Line:
    """The one that has the amount, and no time that fits."""

    text: str
    earlier: str  # what its passage says before it
    number: int  # of its passage
    over: tuple[tuple[int, str], ...]  # the headings over it, with their numbers


def same_time(said: Said, sentence: str, held: Said, here: Line, cited: Sequence[Cited]) -> bool:
    """Whether code can show that the sentence tells this amount of its own time. `cited` are all
    passages that the sentence names."""
    line, sentence = without_basis(here.text), without_basis(sentence)
    if is_of_the_closing(said, sentence):
        # "Up to $5 million for future milestones" is a part of the price.
        plain = re.sub(r"\bfuture\b", " ", here.earlier + line, flags=re.IGNORECASE)
        return not times_in(line) and not OTHER_TIME.search(plain)
    told = times_in(rest_of(own_part(said, sentence)))
    openings = [(one.number, found) for one in cited if (found := opening_of(one.text))]
    same = openings and all(found == openings[0][1] for _, found in openings)
    at, opening = openings[0] if same else (0, None)
    # A heading over the opening line itself is the title of the whole release.
    context = [here.earlier, *(text for number, text in here.over if number > at)]
    if opening and not all(goes_with(one, named(opening, cited)) for one in context):
        opening = None
    first = AGAINST.search(line)
    main = line[: first.start()] if first else line
    if held.number.start >= len(main):
        # "Compared to $4 a year earlier", in both.
        behind = line[len(main) :]
        mine = sentence[said.number.end : said.number.end + 40]
        return (
            opening is not None
            and bool(told.spans)
            and covers(opening, told)
            and is_compared(sentence, said.number.start)
            and not times_in(behind)
            and len(YEAR_BEFORE.findall(behind)) == 1
            and YEAR_BEFORE.search(mine) is not None
            and not OTHER_TIME.search(A_YEAR_BEFORE.sub(" ", behind))
            and not times_in(main)
            and is_plain(main)
        )
    if is_compared(sentence, said.number.start) or not told.spans or LONGER.search(sentence):
        return False
    # "$5 versus $4 for the nine months": the time behind both can be that of both.
    if first and not is_time_before(line[len(main) :]):
        return False
    if re.search(r"\($", line[: held.number.start]):
        return False  # "up 14% (3% for its margin, which fell)"
    own = times_in(main)
    if not own:
        return opening is not None and is_plain(main) and covers(opening, told)
    if OTHER_TIME.search(PERIOD.sub(" ", main)) or len(own.spans) != 1:
        return False
    if own.years:  # it names its quarter, and another passage the days of that one
        known = [one for other in cited for one in periods_in(other.text) if covers(one, own)]
    else:
        known = [opening] if opening and covers(opening, own) and not NOT_YET.search(main) else []
    return any(covers(one, told) for one in known)


def named(opening: Times, cited: Sequence[Cited]) -> Times:
    """With the name of the quarter, when the title over the opening line gives it: "Record Fourth
    Quarter" over "the quarter ended December 31"."""
    titles = {
        text for one in cited if opening_of(one.text) for at, text in one.over if at < one.number
    }
    found = [times_in(one) for one in titles if not LONGER.search(one) and spans_in(one)]
    spans = {span for one in found for span in one.spans}
    if opening.spans != {"three months"} or len(spans) != 1 or not all_quarters(found[0]):
        return opening
    years = {year for one in found for year in one.years}
    return Times(opening.years | years, opening.spans | spans, opening.moments)


def is_label(text: str) -> bool:
    """A title that is stored as plain text."""
    return is_introduction(text) and not re.search(r"[.!?][\"\u201d]?\s*$", text)


def is_introduction(text: str) -> bool:
    """A short line without an amount, as in "For the full year, we did well." """
    amount = any(one.is_amount for one in numbers_in(text))
    return not (amount or BULLET.search(text) or len(text) > MOST_LABEL)


def names_any_time(text: str) -> bool:
    return bool(
        times_in(text) or LONGER.search(text) or OTHER_TIME.search(text) or NOT_YET.search(text)
    )


def without_basis(text: str) -> str:
    """Without "year over year" and "from a year earlier", which say nothing of when it is."""
    for words in (YEAR_ON_YEAR, BASIS):
        text = words.sub(lambda one: "\u00b7" * len(one[0]), text)
    return text


def goes_with(text: str, opening: Times) -> bool:
    """What stands over or before a line names no other time than the release. A title that also
    announces the "quarterly dividend" names none."""
    text = re.sub(r"\bquarterly (?:cash )?dividend\b", "dividend", text, flags=re.IGNORECASE)
    return (
        covers(opening, times_in(text))
        and not LONGER.search(text)
        and is_plain(PERIOD.sub(" ", without_basis(text)))
    )


def is_time_before(behind: str) -> bool:
    """What an amount is compared with has its own time, or none is named."""
    if YEAR_BEFORE.search(behind):
        rest = A_YEAR_BEFORE.sub(" ", behind)
        return not times_in(rest) and not OTHER_TIME.search(rest)
    rest = PERIOD.sub(" ", behind) if periods_in(behind) else behind
    if not times_in(behind):
        return False
    return not LONGER.search(behind) and not times_in(rest) and not OTHER_TIME.search(rest)


def is_of_the_closing(said: Said, sentence: str) -> bool:
    """ "It pays $5 million; the purchase is expected to close by June 2027": only the second part
    has a time, and it is not that of the $5 million."""
    parts = sentence.split(";")
    if len(parts) != 2 or said.number.start > len(parts[0]) or times_in(parts[0]):
        return False
    return bool(BUYS.search(parts[0]) and CLOSING.search(parts[1]) and NOT_YET.search(parts[1]))


def own_part(said: Said, sentence: str) -> str:
    """What stands between two semicolons says nothing of the time of the rest."""
    begin = sentence.rfind(";", 0, said.number.start) + 1
    end = sentence.find(";", said.number.end)
    return sentence[begin : end if end >= 0 else len(sentence)]


def is_plain(main: str) -> bool:
    """It names no time, and speaks of nothing that is still to come."""
    main = THE_QUARTER.sub(" ", main)
    return not OTHER_TIME.search(main) and not NOT_YET.search(main)


BUYS = re.compile(r"\b(?:pay(?:s|ing)?|buy(?:s|ing)?|acquir\w+|purchas\w+)\b", re.IGNORECASE)
CLOSING = re.compile(r"\b(?:clos(?:e|ed|ing)|complet(?:e|ed|ion))\b", re.IGNORECASE)
# The same thing in words that the check of numbers reads rightly.
STEADY = re.compile(
    r"\b(?P<way>up|down|rose|fell|increased|decreased|grew)(?P<by> (?:by )?\d[\d.,]*(?:%| percent))"
    r"(?P<basis> year[- ]over[- ]year)? \((?P<aside>\d[\d.,]*(?:%| percent) (?:at|in|on) (?:an? )?"
    r"(?:constant|steady|local|fixed|stable)[ -](?:\w+ )?(?:currenc\w+|rates?))",
    re.IGNORECASE,
)
DOWNS = ("down", "fell", "decreased")
RANGE = re.compile(
    r"(?P<sign>[$€£₪])(?P<low>\d[\d,]*(?:\.\d+)?)\s*[-\u2013]\s*(?P=sign)"
    r"(?P<high>\d[\d,]*(?:\.\d+)?)"
    r"(?P<scale> (?:thousand|million|billion)\b|(?![\d.,]*\s*\w+illion))"
    r"(?!\s*(?:\w+ )?(?:loss|below|lower|higher|less|more))",
    re.IGNORECASE,
)
BULLET = re.compile(r"^\s*[\u2022\u25cf\u25aa\u00b7]\s*")


def value_of(digits: str) -> float:
    return float(digits.replace(",", ""))


def plainly(text: str) -> str:
    """ "$1 - $2 million" as "$1 million to $2 million", because a dash can also be a minus, and
    "up 5% (4% at constant rates)" with "up" before both."""

    def both(one: re.Match[str]) -> str:
        if value_of(one["low"]) >= value_of(one["high"]):
            return one[0]
        sign, scale = one["sign"], one["scale"]
        return f"{sign}{one['low']}{scale} to {sign}{one['high']}{scale}"

    def aside(one: re.Match[str]) -> str:
        way = "down" if one["way"].lower() in DOWNS else "up"
        return f"{one['way']}{one['by']}{one['basis'] or ''} ({way} {one['aside']}"

    return STEADY.sub(aside, RANGE.sub(both, BULLET.sub("", text)))


def half_a_range(sentence: str, cited: Sequence[str]) -> bool:
    """One end of a range, told as the amount."""
    everything = " ".join(cited)
    for one in RANGE.finditer(everything):
        ends = [one["low"], one["high"]]
        there = [
            re.search(rf"(?<![\d.,]){re.escape(end)}(?![\d]|[.,]\d)", sentence) for end in ends
        ]
        if sum(found is not None for found in there) == 1:
            return True
    return False
