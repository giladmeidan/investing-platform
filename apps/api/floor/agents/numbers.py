"""The numbers in a text, and what the words around each one say about it: its currency, scale,
sign, period and direction. Pure. `fits.py` compares them with a source.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from typing import Literal, get_args

Unit = Literal["percent", "points"]
NumberProblem = Literal[
    "wrong_number", "wrong_name", "wrong_way", "wrong_currency", "wrong_unit", "wrong_period"
]
# From far off to nearly right. The nearest one is what is said about a number.
ORDER: tuple[NumberProblem, ...] = get_args(NumberProblem)

DIGITS = re.compile(r"\d+(?:[.,]\d+)*")
# A raised figure beside a value, as the report reader writes it, and the names of quarters.
NOTE = re.compile(r"\[\d+\]|\bQ[1-4]\b")
YEAR = re.compile(r"(?:19|20)\d\d")

CURRENCIES = {
    "$": r"US ?\$|U\.S\. ?\$|\$|USD|U\.S\. dollars?|US dollars?|dollars?",
    "€": r"€|EUR|euros?",
    "£": r"£|GBP|pounds sterling",
    "₪": r"₪|NIS|ILS|(?:new )?(?:israeli )?shekels?",
    "¥": r"¥|JPY|yen|RMB|CNY|yuan|renminbi",
    "CHF": r"CHF|swiss francs?",
}
# Another country's dollar is another currency: "C$5" is not "$5".
OTHER_DOLLAR = r"(?:[A-Z]{1,3}\$)"
SIGNS = "|".join(f"(?:{one})" for one in CURRENCIES.values())
BEFORE = re.compile(rf"(?<![A-Za-z])({SIGNS}|{OTHER_DOLLAR})[\s(\-\u2212\u2013]*$", re.IGNORECASE)
AFTER = re.compile(rf"\s*(?:of\s+)?({SIGNS}|{OTHER_DOLLAR})(?![A-Za-z])", re.IGNORECASE)

SCALE = re.compile(r"\)?[\s-]*(thousand|million|billion|trillion)\b", re.IGNORECASE)
SHORT = re.compile(r"\s?(bn|mm|[KMBT])\b")  # "$5M", but "5M" alone can be anything
SHORT_FOR = {"K": "thousand", "M": "million", "mm": "million", "B": "billion"}
SHORT_FOR |= {"bn": "billion", "T": "trillion"}
POINTS = re.compile(r"[\s-]*(?:percentage|basis) points?\b|\s*pts?\b", re.IGNORECASE)
PERCENT = re.compile(r"\)?\s*%|[\s-]*per ?cent\b", re.IGNORECASE)
EACH = re.compile(r"[^.,;]{0,24}\b(?:per|each)\b|[^.,;]{0,24}\ba (?:share|unit|year|day)\b", re.I)

# Numbers in words. "One" and "second" are far too common in other meanings.
WORDS = {
    word: str(at)
    for at, word in enumerate(
        "two three four five six seven eight nine ten eleven twelve".split(), start=2
    )
}
WORD = re.compile(
    r"\b("
    + "|".join(WORDS)
    + r"|(?:thir|four|fif|six|seven|eigh|nine)teen|(?:twen|thir|for|fif|six|seven|eigh|nine)ty"
    r"|hundreds?|thousands|millions|billions|dozens?|half|halved|twice|doubl(?:ed|ing|e)"
    r"|tripl(?:ed|ing|e)|quadrupled|twofold|threefold)\b",
    re.IGNORECASE,
)
# "The two are in mediation" counts nothing.
THE_TWO = re.compile(
    r"\bthe two(?= (?:are|were|have|had|compan|sides|parties|agree|disagree|sign|settle))", re.I
)
SPAN = re.compile(
    r"\b(?:(first|second|third|fourth) quarter|(three|six|nine|twelve)[ -]months?"
    r"|Q([1-4])(?!\d)|(first|second) half|(quarter)(?= ended))\b",
    re.IGNORECASE,
)
QUARTERS = {"1": "first", "2": "second", "3": "third", "4": "fourth"}
# "27" in "September 27, 2025" is no number of its own.
MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?"
DATE = re.compile(rf"\b({MONTH}) (\d{{1,2}})(?![\d%.,]*\d|%)|\b(\d{{1,2}}) ({MONTH})(?![a-z])")
# "8% from 2024": that year is what it is compared with.
BASE = re.compile(
    r"\b(?:from|over|against|than|versus|vs\.?|(?:compared|comparison) (?:to|with))"
    r"(?: (?:that|those|the|an?|in|of|for|fiscal|full|year|prior|level))*\s*$",
    re.IGNORECASE,
)
# A month, with its day or without. "May" and "March" only as names.
MOMENT = re.compile(
    r"\b(?:(\d{1,2}) )?(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?"
    r"|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\b\.?"
    r"(?: (\d{1,2})(?![\d%.,]*\d|%))?"
)
SEASON = re.compile(r"\b(?:summer|winter|autumn|spring|fall) of\b", re.IGNORECASE)
POINT = re.compile(r"\b(?:as of|at|until|on)\W+(?:the end of )?$", re.IGNORECASE)
# Parts of a whole, and other sizes in words that WORD does not know.
FRACTION = re.compile(
    r"\b(an?|one|two|three|four|five|six|seven|eight|nine)[ -]"
    r"(third|fifth|sixth|seventh|eighth|ninth|tenth|hundredth"
    r"|(?:quarter|fourth)(?=s?[ -](?:of (?!(?:19|20)\d\d|fiscal|the year)))"
    r"|hundred|thousand|million|billion|trillion)s?\b"
    r"|\b(\w+fold)\b",
    re.IGNORECASE,
)
LAST_QUARTER = re.compile(
    r"\b(?:prior|previous|preceding|last)[ -]quarter\b|\bsequential|\bquarter[- ](?:over|on)[- ]q",
    re.IGNORECASE,
)
REASON = re.compile(r"\b(?:because|due|since|which|where|driven|resulting|caused|began)\b", re.I)
# "Fab 5": the number is a name.
NAMED = re.compile(r"\b[A-Z][A-Za-z]+ $")
COMPARED = re.compile(r"\b(?:compared|versus|vs|against|from)\b", re.IGNORECASE)
# "39% from Asia", "came from customers in Spain": where from, and no comparison.
ORIGIN = re.compile(
    r"(?:(?<=came )|(?<=derived )|(?<=generated ))from (?!\W*[\d$€£₪¥])"
    # A name, also "QXR", but not "FY 2024" or the currency in "USD 4".
    rf"|from (?!{MONTH}(?![a-z]))(?:the )?[A-Z][A-Za-z]+(?: [A-Z][A-Za-z]+)*"
    r"(?!['\u2019\w]| ?(?:[(\d$€£₪¥]|$))"
)
FROM = re.compile(r"\s*,?\s*\bfrom\s*(?:[A-Z]{0,3}[$€£₪¥]?\s*)$")
RANGE = re.compile(r"\s*(?:through|to|until|[-\u2013])\s*", re.IGNORECASE)
DASH = re.compile(rf"(?:\s*\w+illion|%)?\s*[-\u2013]\s*(?:{SIGNS})?\s*", re.IGNORECASE)
UP = re.compile(
    r"\b(?:up|rose|risen|rises?|rising|grew|grown|grows?|growing|growth|increas\w+|higher"
    r"|improv\w+|climb\w*|gain(?:ed|s)?|above|exceed\w*|more than|jump\w*|expand\w*|surg\w+"
    r"|advanced|accelerat\w+|doubl\w+|tripl\w+)\b",
    re.IGNORECASE,
)
DOWN = re.compile(
    r"\b(?:(?<!write-)(?<!mark-)down(?! to \d)|fell|fallen|falls?|falling|declin\w+|decreas\w+"
    r"|lower\w*|dropp?\w*"
    r"|shr[aiu]nk\w*|slip\w*|below|less than|reduc\w+|slid|contract(?:ed|ion)|weakened"
    r"|slow(?:ed|er|s)"
    r"|halv\w+|plung\w+|eased)\b",
    re.IGNORECASE,
)
MOVED = re.compile(
    rf"(?:{UP.pattern}|{DOWN.pattern})"
    r"(?: (?:by|of|about|approximately|nearly|over))*[\s$€£₪]*(?:(?!to\b)\w+ )?$",
    re.IGNORECASE,
)
CHANGED = re.compile(r"\bchang\w+", re.IGNORECASE)
OR = re.compile(r"\W*(?:\w+illion|percent)?\W*or\W*")
# "Up 14% (12% at steady exchange rates)": both are up.
ASIDE = re.compile(r"(?:%| ?per ?cent) \(")
LOSS = re.compile(r"\b(?:loss|losses|lost)\b", re.IGNORECASE)
PROFIT = re.compile(r"\b(?:profits?|income|earn\w*|gains?)\b", re.IGNORECASE)
# Words with which an amount in brackets can stand in a sentence without its minus sign.
LESS = re.compile(
    rf"{LOSS.pattern}|{DOWN.pattern}|\b(?:negative|minus|deficit|out ?flows?|used|costs?|expens\w+"
    r"|charges?|paid|pay\w*|spen[dt]\w*|repurchas\w+|dividends?|tax\w*|headwinds?|unfavou?rable)\b",
    re.IGNORECASE,
)
# "43% a year earlier", "$5 million in the prior year"
YEAR_BEFORE = re.compile(
    r"\b(?:(?:a|one|the) year (?:earlier|before|ago)|year[- ](?:earlier|ago)"
    r"|(?:prior|previous|preceding|last)[ -]year)\b",
    re.IGNORECASE,
)
# Each measure, and the words that name it. "Cost of sales" and "sales in Europe" are other things.
NOT_BEFORE = r"(?<!cost of )(?<!costs of )(?<!cost of net )"
WHOLE = r"(?! (?:in|of|from|outside|to|at|by|per|costs?|and marketing|force|tax\w*)\b(?! \{))"
NAMES = {
    "sales": rf"{NOT_BEFORE}\b(?:net )?(?:sales|revenues?)\b{WHOLE}",
    "operating_profit": r"\boperating (?:profit|income|loss|earnings)\b|\b(?:profit|income|loss)"
    r" from operations\b",
    "net_profit": r"\bnet (?:profit|income|loss|earnings)\b",
    "operating_cash_flow": r"\b(?:operating cash flow|cash flows? from operat\w+"
    r"|cash (?:generated|provided|used) (?:by|in|from) operat\w+)\b",
}
UNCLEAR = {"?"}  # no year fits it


@dataclass(frozen=True)
class Number:
    digits: str
    start: int
    end: int
    currency: str | None = None
    scale: str | None = None
    unit: Unit | None = None
    negative: bool = False

    @property
    def is_year(self) -> bool:
        bare = not (self.currency or self.scale or self.unit)
        return bare and YEAR.fullmatch(self.digits) is not None

    @property
    def kind(self) -> tuple[str | None, str | None]:
        return self.currency, self.unit

    @property
    def is_amount(self) -> bool:
        """It says how much, so it belongs to a time."""
        return bool(self.currency or self.scale or self.unit)


@dataclass(frozen=True)
class Place:
    """A passage a sentence points at. `before` is the text that leads to it, for a table."""

    text: str
    is_table: bool = False
    before: str = ""


def currency_of(words: str) -> str:
    for key, pattern in CURRENCIES.items():
        if re.fullmatch(pattern, words, re.IGNORECASE):
            return key
    return words.upper()  # another country's dollar


def blank(match: re.Match[str]) -> str:
    return " " * len(match[0])


def is_negative(text: str, start: int, end: int) -> bool:
    """A minus sign, or brackets of its own as in accounts: "$(5.2)", "(3)%". In a sentence "(8%)"
    is only an aside."""
    before = re.sub(rf"(?:{SIGNS})\s*$", "", text[max(0, start - 12) : start], flags=re.I)
    if re.search(r"(?:^|[\s($|])[-\u2212]\s?$", before):
        return True
    return text[start - 1 : start] == "(" and text[end : end + 1] == ")"


def dates_in(text: str) -> set[tuple[str, str]]:
    return {((m1 or m2)[:3], d1 or d2) for m1, d1, d2, m2 in DATE.findall(text)}


def numbers_in(text: str) -> list[Number]:
    text = NOTE.sub(blank, text)
    text = DATE.sub(lambda date: re.sub(r"\d", " ", date[0]), text)
    found: list[Number] = []
    for one in DIGITS.finditer(text):
        currency, scale = None, None
        unit: Unit | None = None
        if sign := BEFORE.search(text[max(0, one.start() - 24) : one.start()]):
            currency = currency_of(sign[1])
        at = one.end()
        if word := SCALE.match(text, at):
            scale, at = word[1].lower(), word.end()
        elif currency and (short := SHORT.match(text, at)):
            scale, at = SHORT_FOR.get(short[1]), short.end()
        if not currency and (name := AFTER.match(text, at)):
            # In "2025 $5" the sign belongs to the next number.
            if not re.match(r"[\s(\-\u2212]*\d", text[name.end() :]):
                currency = currency_of(name[1])
        if POINTS.match(text, one.end()):
            unit = "points"
        elif PERCENT.match(text, one.end()):
            unit = "percent"
        negative = is_negative(text, one.start(), one.end())
        found.append(Number(one[0], one.start(), one.end(), currency, scale, unit, negative))
    for at, (low, high) in enumerate(pairwise(found)):
        # "$1.0 - $2.0 million": both are millions, and the second is not below zero.
        if low.kind != high.kind or not DASH.fullmatch(text[low.end : high.start]):
            continue
        found[at + 1] = replace(high, negative=False)
        if low.currency and not low.scale:
            found[at] = replace(low, scale=high.scale)
    return found


def spans_in(text: str) -> set[str]:
    """Parts of a year: "third quarter" (also for "Q3"), "nine months"."""
    found = set()
    for quarter, months, short, half, ended in SPAN.findall(text):
        if quarter or short:
            found.add(f"{(quarter or QUARTERS[short]).lower()} quarter")
        found |= {f"{months.lower()} months"} if months else set()
        found |= {f"{half.lower()} half"} if half else set()
        found |= {"three months"} if ended else set()  # "the quarter ended October 2"
    return found


type Moment = tuple[str, str]  # "Jun" and "30", or "" for no day


@dataclass(frozen=True)
class Said:
    """A number, and what the words around it say about it."""

    number: Number
    years: frozenset[str]  # that it can be of; empty: none is named
    span: str | None  # "third quarter", when that is clear
    before: str  # all of the sentence before it
    after: str  # up to the next number
    moments: frozenset[Moment]  # the months and days that it can be of
    near: str  # the words between the number before it and this one, and those right after it

    @property
    def way(self) -> str | None:
        return one_of(self.near, up=UP, down=DOWN)

    @property
    def is_change(self) -> bool:
        """ "It rose by $1 billion" says nothing about how much it is."""
        return MOVED.search(self.before) is not None

    @property
    def basis(self) -> str | None:
        """What a change is against: the quarter before, or the year before."""
        return one_of(self.after, quarter=LAST_QUARTER, year=YEAR_BEFORE)

    @property
    def result(self) -> str | None:
        return one_of(self.near, loss=LOSS, profit=PROFIT)


def measures_in(text: str) -> set[str]:
    return {name for name, words in NAMES.items() if re.search(words, text, re.IGNORECASE)}


def goes_the_wrong_way(sentence: str) -> bool:
    """ "It fell to 12 from 11": the two numbers say something else than the word."""
    numbers = [one for one in said_in(sentence) if not one.number.is_year]
    for now, then in pairwise(numbers):
        a, b = now.number, then.number
        same = (a.kind, a.scale) == (b.kind, b.scale) and not (a.negative or b.negative)
        between = sentence[a.end : b.start]
        if not same or not re.search(r"\bto\W*(?:[A-Z]{2,3}\W*)?$", now.before):
            continue
        if not re.search(r"\bfrom\W*(?:[A-Z]{2,3}\W*)?$", between) or re.search(r"[;]", between):
            continue
        change = float(a.digits.replace(",", "")) - float(b.digits.replace(",", ""))
        if (now.way == "up" and change < 0) or (now.way == "down" and change > 0):
            return True
    return False


def one_of(text: str, **kinds: re.Pattern[str]) -> str | None:
    """The only kind of word that stands there. None: no kind, or both."""
    found = [name for name, pattern in kinds.items() if pattern.search(text)]
    return found[0] if len(found) == 1 else None


def said_in(text: str) -> list[Said]:
    numbers = numbers_in(text)
    return [
        Said(
            one,
            frozenset(years_of(one, numbers, text)),
            span_of(one, numbers, text),
            text[: one.start],
            words_after(at, numbers, text),
            moments_of(one, numbers, text),
            words_near(at, numbers, text),
        )
        for at, one in enumerate(numbers)
    ]


def words_after(at: int, numbers: Sequence[Number], text: str) -> str:
    after = [one.start for one in numbers[at + 1 :] if not one.is_year]
    return text[numbers[at].end : after[0] if after else len(text)]


def words_near(at: int, numbers: Sequence[Number], text: str) -> str:
    number = numbers[at]
    before = [one.end for one in numbers[:at] if not one.is_year]
    # "It rose $1 billion, or 8%": both rose.
    between = text[before[-1] : number.start] if before else ""
    if any(one.fullmatch(between) for one in (OR, ASIDE, DASH)):
        before.pop()
    after = re.match(r"\W*(?:\w+ ?){0,1}\W*(?:higher|lower|less|more|increase|decrease|decline"
                     r"|growth|loss|profit)?", text[number.end :])  # fmt: skip
    return f"{text[before[-1] if before else 0 : number.start]} {after[0] if after else ''}"


def in_turn(number: Number, numbers: Sequence[Number], turn: int) -> set[str]:
    """ "In 2025 and 2024 they were $6 and $5, respectively": each kind of number in its order."""
    names = list(dict.fromkeys(one.digits for one in numbers if one.is_year and one.start < turn))
    if len(names) < 2:
        return set(UNCLEAR)
    if number.start > turn:  # "... respectively, an increase of 20%"
        return {names[0]}
    peers = [
        one for one in numbers if one.start < turn and not one.is_year and one.kind == number.kind
    ]
    if len(peers) % len(names):
        return set(UNCLEAR)
    return {names[peers.index(number) % len(names)]}


def years_of(number: Number, numbers: Sequence[Number], text: str) -> set[str]:
    """The year a reader takes a number to be of: "5 in 2025, from 4 in 2024"."""
    at = numbers.index(number)
    years = [one for one in numbers if one.is_year]
    if number.is_year or not years:
        return set()
    if turn := re.search(r"\brespectively\b", text, re.IGNORECASE):
        return in_turn(number, numbers, turn.start())
    before, after = numbers[:at], numbers[at + 1 :]
    if after and OR.fullmatch(text[number.end : after[0].start]):
        after = after[1:]  # "$5 million, or 2% of sales, in 2025": two words for one amount
    next_one = next((one.start for one in after), len(text))
    # "Up 66% from a year ago" is of this year, and "up from $4 a year ago" is not.
    grew = MOVED.search(text[: number.start]) and not FROM.search(text[: number.start])
    if YEAR_BEFORE.search(text[number.end : next_one]) and not grew:
        return {str(int(main_year(numbers, text) or 1) - 1)}
    compared = None
    if after and after[0].is_year:
        if len({one.digits for one in years}) == 1 and is_the_old_one(number, before, text):
            return {str(int(after[0].digits) - 1)}
        if not BASE.search(text[number.end : after[0].start]):
            return {after[0].digits}
        compared = after[0].digits
    if earlier := [one for one in before if one.is_year]:
        last = earlier[-1]
        if len(earlier) > 1 and before[before.index(last) - 1] == earlier[-2]:
            between = text[earlier[-2].end : last.start]
            if RANGE.fullmatch(between):  # "2007 through 2009" is one time
                return {earlier[-2].digits, last.digits}
            if before[-1] == last:
                return set(UNCLEAR)
        # "$5 in 2025, compared to $4 in 2024, an increase of 25%" is of 2025.
        since = text[last.end : number.start]
        behind = [one.digits for one in after if one.is_year]
        if (than := comparison_in(since)) and REASON.search(since, than.end()):
            # "$5 in 2025, from $4 a year earlier, driven by $1 of new shops"
            return {main_year(numbers, text) or "?"}
        if than:  # "$5 in 2025, compared with $4, or 2% of sales, in 2024"
            if behind:
                return {behind[0]}
            # "$5 in 2025, up from $4" can only mean the year before.
            about = main_year(numbers, text)
            next_to_it = re.fullmatch(r"[^\w]*(?:[A-Z]{2,3}\W*)?", since[than.end() :])
            return {str(int(about) - 1)} if about and next_to_it else set(UNCLEAR)
        around = since + re.split(r"[.;]\s", text[number.end : number.end + 40])[0]
        moved = UP.search(around) or DOWN.search(around) or REASON.search(since)
        if moved and comparison_in(text[: last.start]) and (about := main_year(numbers, text)):
            return {about}
        return {last.digits}
    later = [one.digits for one in after if one.is_year and one.digits != compared]
    return {later[0]} if later else set(UNCLEAR) if number.is_amount else set()


def comparison_in(text: str) -> re.Match[str] | None:
    """The first word that compares. "Up from Asia" can, and "39% from Asia" does not."""
    for one in COMPARED.finditer(text):
        clause = re.split(r"[,;.]\s", text[: one.start()])[-1]
        if not ORIGIN.match(text, one.start()) or UP.search(clause) or DOWN.search(clause):
            return one
    return None


def is_the_old_one(number: Number, before: Sequence[Number], text: str) -> bool:
    """In "it rose to 5% from 4% in 2025" the 4% is of the year before."""
    if not before or before[-1].kind != number.kind:
        return False
    last = before[-1]
    to = re.search(r"\bto [^\w]*$", text[: last.start])
    between = re.sub(r"^(?:\W*(?:\w+illion|per ?cent)\b)?[%)]*", "", text[last.end : number.start])
    return bool(to and FROM.fullmatch(between))


def main_year(numbers: Sequence[Number], text: str) -> str | None:
    """The year a sentence is about: the first one that is not what it is compared with."""
    years = [one for one in numbers if one.is_year]
    about = [one.digits for one in years if not BASE.search(text[: one.start])]
    return about[0] if about else None


def span_of(number: Number, numbers: Sequence[Number], text: str) -> str | None:
    """The part of a year that stands nearest: up to the next amount, or before it."""
    names = spans_in(text)
    if len(names) < 2:
        # Behind such words it is the time of a reason: "... because a shop opened in the third
        # quarter".
        first = SPAN.search(text, number.end) if not SPAN.search(text[: number.start]) else None
        aside = first and REASON.search(text[number.end : first.start()])
        return None if aside else next(iter(names), None)
    after = [one.start for one in numbers if one.start > number.start and not one.is_year]
    behind = spans_in(text[number.end : after[0] if after else len(text)])
    if len(behind) == 1:
        return next(iter(behind))
    before = [text[one.start() : one.end() + 6] for one in SPAN.finditer(text[: number.start])]
    return next(iter(spans_in(before[-1])), None) if before and not behind else None


def moments_in(text: str) -> list[tuple[int, Moment]]:
    return [
        (one.start(), (one[2][:3], (one[1] or one[3] or "").lstrip("0")))
        for one in MOMENT.finditer(text)
    ]


def moments_of(number: Number, numbers: Sequence[Number], text: str) -> frozenset[Moment]:
    """The month or day that stands nearest: up to the next amount, or before it. More than one
    when it is not clear."""
    found = moments_in(text)
    if len(names := list(dict.fromkeys(one for _, one in found))) < 2:
        aside = found and found[0][0] > number.end
        if is_the_old_one(number, numbers[: numbers.index(number)], text):
            return frozenset()  # "it rose to 5% from 4% in the quarter ended June 30"
        if aside and REASON.search(text[number.end : found[0][0]]):
            return frozenset()  # the time of a reason
        # "During 2026 it spent $5, and in April 2026 it said ...": April is of something else.
        if aside and re.search(r"\band\b|;", text[number.end : found[0][0]]):
            if any(one.is_year and one.start < number.start for one in numbers):
                return frozenset()
        # "$5 in the quarter ended October 2, up from $4": the $4 is of another time.
        old = found and comparison_in(text[found[0][0] : number.start])
        return frozenset() if old and found[0][0] < number.start else frozenset(names)
    amounts = [one for one in numbers if not one.is_year]
    if turn := re.search(r"\brespectively\b", text, re.IGNORECASE):
        peers = [one for one in amounts if one.start < turn.start() and one.kind == number.kind]
        if number in peers and len(peers) % len(names) == 0:
            return frozenset({names[peers.index(number) % len(names)]})
        return frozenset(names)
    after = next((one.start for one in amounts if one.start > number.start), len(text))
    behind = [one for at, one in found if number.end <= at < after]
    # Only a reason before the date takes it: "4% for May, due to prices" is still of May.
    date = next((at for at, _ in found if number.end <= at), after)
    if behind and not REASON.search(text[number.end : date]):
        return frozenset(behind[:1])
    before = [one for at, one in found if at < number.start]
    # "$5 in June, compared to $4 in May, an increase of 25%" is of June.
    last = max((at for at, _ in found if at < number.start), default=0)
    since = text[last : number.start]
    if (UP.search(since) or DOWN.search(since)) and comparison_in(text[:last]):
        return frozenset(before)
    return frozenset(before[-1:] or behind[:1] or names)


def same_moment(one: Moment, other: Moment) -> bool:
    return one[0] == other[0] and (one[1] == other[1] or not one[1] or not other[1])


RATES = {
    "quarter": (
        r"\bquarterly\b|\b(?:per|a|each|every|the|this) quarter\b(?! of)",
        r"quarter|three months",
    ),
    "month": (r"\bmonthly\b|\b(?:per|a|each|every) month\b", r"month"),
    "week": (r"\bweekly\b|\b(?:per|a|each|every) week\b", r"week"),
    "day": (r"\bdaily\b|\b(?:per|a|each|every) day\b", r"day|daily"),
}


def has_strange_rate(sentence: str, around: str) -> bool:
    """ "A month" or "quarterly", when the source speaks of neither."""
    return any(
        re.search(said, sentence, re.I) and not re.search(rf"\b(?:{there})", around, re.I)
        for said, there in RATES.values()
    )


def fractions_in(text: str) -> set[tuple[str, str]]:
    """ "A third" and "one-third" are the same, and "one-fourth" is a quarter."""
    return {
        (
            "one" if count.lower() in ("a", "an") else count.lower(),
            (size or fold).lower().replace("fourth", "quarter"),
        )
        for count, size, fold in FRACTION.findall(text)
    }


def sentences_of(text: str) -> list[tuple[int, int]]:
    ends = [one.end() for one in re.finditer(r"[.;!?]\s+(?=[A-Z(\u2022])", text)]
    ends = [end for end in ends if not re.search(r"\b(?:U\.S|vs|approx|No|Inc|Corp|Ltd|Co)\.\s+$",
                                                  text[:end])]  # fmt: skip
    return list(zip([0, *ends], [*ends, len(text)], strict=True))


def years_alone(cell: str) -> list[str]:
    """The years of a title. An amount that looks like a year is not one."""
    return [one.digits for one in numbers_in(cell) if one.is_year]


def sign_problem(said: Said, negative: bool) -> bool:
    if negative:
        return not (said.number.negative or LESS.search(said.near))
    return said.number.negative
