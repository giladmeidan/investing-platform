"""The numbers in a text, and whether a sentence's numbers stand in the passages it points at.

Pure: no network, no database, no model. A number is compared letter for letter, together with
its currency, its scale ("million") and its period. When it is not clear, the answer is no: a
sentence that is left out costs little, and a wrong number costs the owner's trust.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

Unit = Literal["percent", "points"]
NumberProblem = Literal["wrong_number", "wrong_currency", "wrong_unit", "wrong_period"]
# From far off to nearly right. The nearest one is what is said about a number.
ORDER: tuple[NumberProblem, ...] = ("wrong_number", "wrong_currency", "wrong_unit", "wrong_period")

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
SCALES = re.compile(r"\b(thousand|million|billion)s\b", re.IGNORECASE)  # "(in millions)"
POINTS = re.compile(r"[\s-]*(?:percentage|basis) points?\b|\s*pts?\b", re.IGNORECASE)
PERCENT = re.compile(r"\s*%|[\s-]*per ?cent\b", re.IGNORECASE)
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
SPAN = re.compile(
    r"\b(?:(first|second|third|fourth) quarter|(three|six|nine|twelve)[ -]months?"
    r"|Q([1-4])(?!\d)|(first|second) half)\b",
    re.IGNORECASE,
)
QUARTERS = {"1": "first", "2": "second", "3": "third", "4": "fourth"}
MONTHS = re.compile(r"\b(three|six|nine|twelve)[ -]months?\b|\b(year|quarter)s? ended\b", re.I)


@dataclass(frozen=True)
class Number:
    digits: str
    start: int
    end: int
    currency: str | None = None
    scale: str | None = None
    unit: Unit | None = None

    @property
    def is_year(self) -> bool:
        bare = not (self.currency or self.scale or self.unit)
        return bare and YEAR.fullmatch(self.digits) is not None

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


def numbers_in(text: str) -> list[Number]:
    text = NOTE.sub(lambda note: " " * len(note[0]), text)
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
        found.append(Number(one[0], one.start(), one.end(), currency, scale, unit))
    return found


def spans_in(text: str) -> set[str]:
    """Parts of a year: "third quarter" (also for "Q3"), "nine months"."""
    found = set()
    for quarter, months, short, half in SPAN.findall(text):
        if quarter or short:
            found.add(f"{(quarter or QUARTERS[short]).lower()} quarter")
        found |= {f"{months.lower()} months"} if months else set()
        found |= {f"{half.lower()} half"} if half else set()
    return found


def problem_with_numbers(sentence: str, places: Sequence[Place]) -> NumberProblem | None:
    """The first thing wrong with a number, a number in words or a period of the sentence."""
    numbers = numbers_in(sentence)
    everything = "\n".join(place.text for place in places)
    around = "\n".join([everything, *(place.before for place in places if place.is_table)])
    held = {one.digits for one in numbers_in(everything)}
    years = {one.digits for one in numbers_in(around)}
    words = set(re.findall(r"\w+", everything.lower()))
    digits = {number: word for word, number in WORDS.items()}
    for number in numbers:
        if number.is_year:
            if number.digits not in years:
                return "wrong_period"
            continue
        period = period_of(number, numbers)
        if number.digits in digits and not number.is_amount and digits[number.digits] in words:
            continue  # "5 countries" for "five countries"
        said = [stands_in(number, period, sentence, place) for place in places]
        if None not in said:
            return max((one for one in said if one), key=ORDER.index, default="wrong_number")
    if not spans_in(sentence) <= spans_in(around):
        return "wrong_period"
    for word in WORD.findall(SPAN.sub(" ", sentence)):
        if word.lower() not in words and WORDS.get(word.lower()) not in held:
            return "wrong_number"
    return None


def period_of(number: Number, numbers: Sequence[Number]) -> str | None:
    """The year a reader takes a number to be of: "5 in 2025, from 4 in 2024"."""
    at = numbers.index(number)
    if at + 1 < len(numbers) and numbers[at + 1].is_year:
        return numbers[at + 1].digits
    before = [one.digits for one in numbers[:at] if one.is_year]
    return before[-1] if before else None


def stands_in(
    number: Number, period: str | None, sentence: str, place: Place
) -> NumberProblem | None:
    """None when the place has this number, meaning the same."""
    here = [one for one in numbers_in(place.text) if one.digits == number.digits]
    said: list[NumberProblem | None] = [
        table_problem(number, period, sentence, one, place)
        if place.is_table
        else text_problem(number, period, one, place.text)
        for one in here
    ]
    if None in said:
        return None
    return max((one for one in said if one), key=ORDER.index, default="wrong_number")


def text_problem(
    number: Number, period: str | None, held: Number, text: str
) -> NumberProblem | None:
    if number.currency != held.currency:
        return "wrong_currency"
    if (number.scale, number.unit) != (held.scale, held.unit):
        return "wrong_unit"
    if not number.is_amount:
        return None
    # Which year of a sentence belongs to which number is for a reader to judge. But a year that
    # its sentence does not name at all, while it names others, is a wrong one.
    near = {one.digits for one in numbers_in(sentence_around(text, held.start)) if one.is_year}
    return "wrong_period" if period and near and period not in near else None


def sentence_around(text: str, at: int) -> str:
    ends = [one.end() for one in re.finditer(r"[.;!?]\s+(?=[A-Z(])", text)]
    start = max((end for end in ends if end <= at), default=0)
    return text[start : min((end for end in ends if end > at), default=len(text))]


def table_problem(
    number: Number, period: str | None, sentence: str, held: Number, place: Place
) -> NumberProblem | None:
    text = place.text
    own = {one.currency for one in numbers_in(text) if one.currency}
    near = own or {one for one in CURRENCIES if names_currency(place.before, one)}
    if number.currency:
        if held.currency not in (None, number.currency):
            return "wrong_currency"
        if held.currency is None and number.currency not in near:
            return "wrong_currency"
    elif held.currency or (number.scale and own):
        return "wrong_currency"

    if number.unit != held.unit:
        # Often only the title of the column has the sign.
        has_sign = number.unit == "percent" and re.search(r"%|per ?cent", text, re.IGNORECASE)
        if held.unit or not has_sign:
            return "wrong_unit"
    if number.unit is None:
        each = EACH.match(sentence, number.end) and re.search(r"\bper\b", text, re.IGNORECASE)
        scale = held.scale or scale_of(place)
        if number.scale != (None if each and not number.scale else scale):
            return "wrong_unit"
        if number.currency and not (scale or each):
            return "wrong_unit"  # it may well be in millions, and the table does not say so

    if not number.is_amount:
        return None
    year, months = titles_of(text, held.start)
    if year and period != year:
        return "wrong_period"
    if months and months not in spans_in(sentence):
        in_words = {"three months": r"\bquarter", "twelve months": r"\byear|\bannual"}
        if not re.search(in_words.get(months, r"(?!)"), sentence, re.IGNORECASE):
            return "wrong_period"
    return None


def names_currency(text: str, currency: str) -> bool:
    return (
        re.search(rf"(?<![A-Za-z])(?:{CURRENCIES[currency]})(?![A-Za-z])", text, re.I) is not None
    )


def scale_of(place: Place) -> str | None:
    """What a table's numbers are in: its own words, or the nearest ones above it."""
    if own := SCALES.search(place.text):
        return own[1].lower()
    above = SCALES.findall(place.before)
    return above[-1].lower() if above else None


def titles_of(table: str, at: int) -> tuple[str | None, str | None]:
    """The year above a cell or at the beginning of its line, and its months if that matters."""
    lines = table.split("\n")
    row = table.count("\n", 0, at)
    start = table.rfind("\n", 0, at) + 1
    column = table.count(" | ", start, at)
    grid = [line.split(" | ") for line in lines]

    year = None
    for cells in reversed(grid[:row]):
        if len(cells) > column and (found := years_alone(cells[column])):
            # A title with two years, such as "2025 against 2024", names no single one.
            year = found[0] if len(set(found)) == 1 else None
            break
    if year is None and column and len(found := years_alone(grid[row][0])) == 1:
        year = found[0]

    spans: list[tuple[int, int, str]] = []
    for at_row, cells in enumerate(grid):
        for at_column, cell in enumerate(cells):
            if title := MONTHS.search(cell):
                name = f"{title[1].lower()} months" if title[1] else "twelve months"
                if (title[2] or "").lower() == "quarter":
                    name = "three months"
                spans.append((at_row, at_column, name))
    months = None
    if len({name for _, _, name in spans}) > 1:  # one table with quarters and longer times
        above = [one for one in spans if one[0] < row and one[1] <= column]
        if above:
            last = max(one[0] for one in above)
            months = max(one for one in above if one[0] == last)[2]
    return year, months


def years_alone(cell: str) -> list[str]:
    """The years of a title. An amount that looks like a year is not one."""
    return [one.digits for one in numbers_in(cell) if one.is_year]
