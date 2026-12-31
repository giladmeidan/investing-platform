"""Whether a number of a sentence stands in a table of a report, meaning the same. Pure.

The report reader keeps a table's lines and columns, so code can see the titles that belong to a
cell: its row, the section above it, its column with year and months, and the scale.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cached_property

from floor.agents.numbers import (
    CHANGED,
    CURRENCIES,
    DOWN,
    EACH,
    Moment,
    Number,
    NumberProblem,
    Place,
    Said,
    moments_in,
    numbers_in,
    said_in,
    same_moment,
    sign_problem,
    spans_in,
    years_alone,
)

SCALE_WORD = r"(thousand|million|billion)s"
MONEY = r"(?:dollars?|shekels?|euros?|NIS|ILS|USD|EUR|U\.S\.|\$|€|₪)"
# "(in millions)", "NIS millions", "millions of dollars". Not "we serve millions of customers".
SCALES = re.compile(
    rf"\bin (?:\w+ )?{SCALE_WORD}\b(?! of (?!{MONEY}))"
    rf"|{MONEY}[ ,(]*(?:in )?{SCALE_WORD}\b|\b{SCALE_WORD} of (?:\w+ )?{MONEY}"
    rf"|\({SCALE_WORD}\b",
    re.IGNORECASE,
)
MONTHS = re.compile(r"\b(three|six|nine|twelve)[ -]months?\b|\b(year|quarter)s? ended\b", re.I)
CHANGE = re.compile(r"\b(?:vs|versus|change|variance|increase|decrease|growth)\b", re.IGNORECASE)

# Words of a title that name nothing, and different words for one thing.
EMPTY = set(
    "a an the of in and or for to by from as at on with per all year years ended ending months"
    " month three six nine twelve quarter fiscal thousands millions billions million thousand"
    " dollars dollar usd nis total totals subtotal net january february march april may june july"
    " august september october november december were was its it".split()
)
SAME = {
    **dict.fromkeys("sales sale sell sells sold revenue revenues".split(), "sale"),
    **dict.fromkeys("earned earns earning earnings income profit profits".split(), "earn"),
    **dict.fromkeys("losses lost".split(), "loss"),
    **dict.fromkeys("employees people workers staff".split(), "employee"),
    **dict.fromkeys("expense expenses cost costs".split(), "cost"),
}


# Words for what is measured, which many rows can share.
MEASURES = {"sale", "earn", "loss", "cost", "gros", "margin", "operating", "percentage"}


def name_words(text: str) -> set[str]:
    """What a title or a sentence names, each word in one form."""
    text = re.sub(r"\((loss|losses)\)", r"\1", text.lower())  # "income (loss)" can be either
    words = re.findall(r"[a-z]+", re.sub(r"\([^)]*\)", " ", text))
    return {SAME.get(one, one.rstrip("s")) for one in words if len(one) > 1} - {""}


def telling(words: set[str]) -> set[str]:
    return {one for one in words if one not in EMPTY and one + "s" not in EMPTY}


@dataclass(frozen=True)
class Table:
    text: str

    @cached_property
    def grid(self) -> list[list[str]]:
        return [line.split(" | ") for line in self.text.split("\n")]

    @cached_property
    def values(self) -> list[bool]:
        """Which rows hold values, not only titles."""
        return [
            any(not one.is_year for cell in cells[1:] for one in numbers_in(cell))
            for cells in self.grid
        ]

    def at(self, position: int) -> tuple[int, int]:
        start = self.text.rfind("\n", 0, position) + 1
        return self.text.count("\n", 0, position), self.text.count(" | ", start, position)

    def in_percent(self, row: int, column: int) -> bool:
        """Often only the first and the last value of a column have the sign."""
        cells = {
            at: cells[column]
            for at, cells in enumerate(self.grid)
            if self.values[at] and len(cells) > column and numbers_in(cells[column])
        }
        ends = "%" in cells[min(cells)] and "%" in cells[max(cells)] if cells else False
        plain = not any(one.currency for cell in cells.values() for one in numbers_in(cell))
        return ends and plain and row in cells

    def section(self, row: int) -> str:
        """The nearest title above a row that has no values, such as "Gross margin:"."""
        for at in range(row - 1, -1, -1):
            if not self.values[at] and self.grid[at][0].strip() and at > 0:
                return self.grid[at][0]
        return ""

    def heads(self, row: int, column: int) -> list[str]:
        """The titles above a cell, the nearest first. An empty one belongs to its left."""
        first = next((at for at, one in enumerate(self.values) if one), len(self.grid))
        found = []
        for cells in reversed(self.grid[: min(row, first)]):
            left = [one for one in cells[1 : column + 1] if one.strip()]
            if len(cells) > column and left:
                found.append(left[-1])
        return found

    def year(self, row: int, column: int) -> str | None:
        """The year of a cell. "?" when the table has years and it is not clear which."""
        own = years_alone(self.grid[row][0])
        if column and len(set(own)) == 1:
            return own[0]
        for cells in reversed(self.grid[:row]):
            named = {at: found for at, one in enumerate(cells) if (found := years_alone(one))}
            if not named:
                continue
            if column in named:
                return max(named[column])  # "2025 against 2024" is a change in 2025
            left = [at for at in named if at < column and at]
            right = [at for at in named if at > column]
            title = cells[column] if len(cells) > column else ""
            if CHANGE.search(title) and not right:
                years = {year for found in named.values() for year in found}
                return max(years) if len(years) == 2 or len(left) == 1 else "?"
            if not left:
                return "?"
            # "2026 | 2025 | Change"
            if CHANGE.search(title) and left[-2:] == [column - 2, column - 1]:
                return max(year for at in left[-2:] for year in named[at])
            # One title can stand over several columns, also "2025 versus 2024".
            title = cells[left[-1]]
            one = len(set(named[left[-1]])) == 1
            return max(named[left[-1]]) if one or CHANGE.search(title) else "?"
        return None

    def months(self, row: int, column: int) -> str | None:
        """Its months, in a table that has quarters and longer times."""
        spans: list[tuple[int, int, str]] = []
        for at_row, cells in enumerate(self.grid):
            for at_column, cell in enumerate(cells):
                if at_column and len(own := spans_in(cell)) == 1:  # "Q2 2026", "First Half"
                    spans.append((at_row, at_column, next(iter(own))))
                elif title := MONTHS.search(cell):
                    name = f"{title[1].lower()} months" if title[1] else "twelve months"
                    if (title[2] or "").lower() == "quarter":
                        name = "three months"
                    spans.append((at_row, at_column, name))
        if len({name for _, _, name in spans}) < 2:
            return None
        above = [one for one in spans if one[0] < row and one[1] <= column]
        last = max((one[0] for one in above), default=0)
        return max(one for one in above if one[0] == last)[2] if above else "?"

    def moment(self, row: int, column: int) -> Moment | None:
        """Its month or day, when another column of the same year has another one."""
        for cells in reversed(self.grid[:row]):
            named = {at: one[0][1] for at, cell in enumerate(cells) if (one := moments_in(cell))}
            named.pop(0, None)
            left = [at for at in named if at <= column]
            if len(set(named.values())) < 2 or not left:
                continue
            mine = named[left[-1]]
            year = years_alone(cells[left[-1]])
            twins = [
                at for at, one in named.items() if one != mine and years_alone(cells[at]) == year
            ]
            return mine if twins else None
        return None


def table_problems(said: Said, sentence: str, place: Place) -> list[NumberProblem | None]:
    table = Table(place.text)
    return [
        problem_in(said, sentence, one, table, place)
        for one in numbers_in(place.text)
        if one.digits == said.number.digits
    ]


def problem_in(
    said: Said, sentence: str, held: Number, table: Table, place: Place
) -> NumberProblem | None:
    number = said.number
    row, column = table.at(held.start)
    if problem := money_problem(number, sentence, held, table, place):
        return problem
    if problem := name_problem(said, sentence, table, row, column):
        return problem
    title, heads = table.grid[row][0], " ".join(table.heads(row, column))
    if sign_problem(said, held.negative):
        return "wrong_number"
    if re.search(r"\((?:loss|losses)\)", title, re.IGNORECASE) and not held.negative:
        if said.result == "loss":
            return "wrong_name"
    if CHANGE.search(f"{title} {heads}"):
        if said.way == ("up" if held.negative else "down") and not DOWN.search(title):
            return "wrong_way"

    if (
        CHANGE.search(heads)
        and not CHANGE.search(title)
        and not (said.is_change or said.way or CHANGED.search(sentence))
    ):
        return "wrong_name"  # by how much it moved, not how much it is
    if not number.is_amount:
        return None
    mine = {one for cell in table.heads(row, column) for _, one in moments_in(cell)}
    if said.moments and mine:
        if not any(same_moment(one, other) for one in said.moments for other in mine):
            return "wrong_period"
    elif table.moment(row, column):
        return "wrong_period"  # the sentence does not say which of the two
    year, months = table.year(row, column), table.months(row, column)
    if year and said.years != {year}:
        return "wrong_period"
    if months and months not in ({said.span} if said.span else spans_in(sentence)):
        in_words = {"three months": r"\bquarter", "twelve months": r"\byear|\bannual"}
        if not re.search(in_words.get(months, r"(?!)"), sentence, re.IGNORECASE):
            return "wrong_period"
    return None


def money_problem(
    number: Number, sentence: str, held: Number, table: Table, place: Place
) -> NumberProblem | None:
    text = place.text
    own = {one.currency for one in numbers_in(text) if one.currency}
    near = own or {one for one in CURRENCIES if names_currency(place.before + text, one)}
    if number.currency:
        if held.currency not in (None, number.currency):
            return "wrong_currency"
        if held.currency is None and number.currency not in near:
            return "wrong_currency"

    row, column = table.at(held.start)
    title, heads = table.grid[row][0], table.heads(row, column)
    if number.unit != held.unit:
        # Often only the title has the sign.
        titles = " ".join([title, *heads])
        has_sign = number.unit == "percent" and (
            re.search(r"%|per ?cent", titles, re.I) or table.in_percent(row, column)
        )
        if held.unit or not has_sign:
            return "wrong_unit"
    if number.unit is None:
        each = re.search(r"\bper\b", f"{title} {table.section(row)}", re.IGNORECASE)
        if each and not number.scale:
            return None if EACH.match(sentence, number.end) else "wrong_unit"
        scale = held.scale or scale_of(table, row, column, place.before)
        if number.scale != (None if each else scale):
            return "wrong_unit"
        if number.currency and not scale:
            return "wrong_unit"  # it may well be in millions, and the table does not say so
        # A count, such as subscribers, has a scale in its own row. An amount needs its currency.
        counted = held.scale or first_scale(title)
        if number.scale and not number.currency and (held.currency or (own and not counted)):
            return "wrong_currency"
    return None


def names_currency(text: str, currency: str) -> bool:
    return (
        re.search(rf"(?<![A-Za-z])(?:{CURRENCIES[currency]})(?![A-Za-z])", text, re.I) is not None
    )


def first_scale(text: str) -> str | None:
    found = SCALES.search(text)
    return next(one for one in found.groups() if one).lower() if found else None


def scale_of(table: Table, row: int, column: int, before: str) -> str | None:
    """What a cell is in: by its row, its column, the table's titles, or the nearest line above."""
    first = next((at for at, one in enumerate(table.values) if one), len(table.grid))
    corner = " ".join(cell for cells in table.grid[:first] for cell in cells)
    near = [table.grid[row][0], *table.heads(row, column), table.section(row), corner]
    near += reversed(before.split("\n"))
    return next((scale for one in near if (scale := first_scale(one))), None)


def name_problem(
    said: Said, sentence: str, table: Table, row: int, column: int
) -> NumberProblem | None:
    """Whether the sentence names the row that the number stands in, and no other one better."""
    rows = {at: row_name(table, at, column) for at, one in enumerate(table.values) if one}
    if row not in rows:
        return None  # a number in a title
    others = [name for at, name in rows.items() if at != row]
    # "42% United States, 13% Japan": there the names come after the numbers.
    first = next(one for one in said_in(sentence) if not one.number.is_year)
    names_follow = not any(match(name_words(first.before), one)[0] for one in rows.values())
    near = name_words(said.after if names_follow else said.near)
    whole = name_words(sentence)
    # The words right before a number name it. When they name no row, the whole sentence does.
    words = near if any(match(near, one)[0] for one in [rows[row], *others]) else whole
    mine = match(words, rows[row])
    only_total = not telling(rows[row][0])
    if not mine[0] and not (only_total and rows[row][0]):
        return "wrong_name"
    if any(match(words, one) > mine for one in others):
        return "wrong_name"
    return None


type Name = tuple[set[str], set[str]]


def row_name(table: Table, row: int, column: int) -> Name:
    """The words of its title, and those of the section it stands in."""
    own = name_words(table.grid[row][0])
    if not own - EMPTY:  # a year, or nothing: then the columns have the names
        heads = name_words(" ".join(table.heads(row, column)))
        own |= telling(heads)
    return own, telling(name_words(table.section(row)))


def match(words: set[str], name: Name) -> tuple[int, int, int]:
    """How well words fit a name: so many are the same, and so few of the name are missing."""
    own, section = name
    same = telling(own & words)
    if not same:
        return 0, 0, 0
    also = len(own & words) - len(same)
    known = len(same) + also + len(section & words - own)
    # "iPhone net sales" names the row "iPhone", and not "Total net sales".
    return 1 + len(same - MEASURES), known, -len(own - words)
