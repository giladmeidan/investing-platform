"""Of when an amount of a press release is. Pure.

A release names its quarter once, in its opening line, and gives the amounts in lines of their own.
The check of numbers (`agents/fits.py`) wants both in one passage, and takes out nearly every true
sentence on results. Here code proves the time over two passages that the sentence names. What it
cannot prove stays refused.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, replace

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
from floor.agents.tables import Table, name_words, telling

# "Third quarter of fiscal year 2026, ended August 4, 2026", also "fiscal 2026 third quarter".
PERIOD = re.compile(
    rf"(?:\b(?:fiscal (?:year )?)?(?:19|20)\d\d )?{SPAN.pattern}"
    rf"(?:[\s,()]|\b(?:of|the|for|fiscal|year|quarter|ended|ending|{MONTH}|\d{{1,2}}"
    r"|(?:19|20)\d\d)(?![\w%]))*",
    re.IGNORECASE,
)
MOST_LABEL = 120  # characters
# "And provided guidance for its fourth quarter" is not what the results are about.
ALSO_GUIDES = re.compile(
    r"\b(?:provid|issu|gave|giv|updat)\w* (?:its |an? )?(?:guidance|outlook) for (?:its |the )?"
    rf"{PERIOD.pattern}",
    re.IGNORECASE,
)
A_RANGE = re.compile(
    r"\d(?: \w+illion)? to [$€£₪]|\bbetween\b|\bplus or minus\b|±|\+/-", re.IGNORECASE
)
HAS_BEEN = re.compile(
    r"\b(?:was|were|rose|fell|grew|increased|decreased|declined|reached|totall?ed|had|earned"
    r"|amounted|came)\b",
    re.IGNORECASE,
)
OF_A_RELEASE = re.compile(r"\bissued (?:a|its) (?:press|news|earnings) release\b", re.IGNORECASE)
QUARTERLY_DIVIDEND = re.compile(r"\bquarterly (?:cash )?dividend\b", re.IGNORECASE)
FULL_DATE = re.compile(
    rf"\b(?:{MONTH} \d{{1,2}}|\d{{1,2}} {MONTH}),? (?:19|20)\d\d\b", re.IGNORECASE
)
ANY_TIME = re.compile(
    r"\b(?:\w*years?|yearly|annual\w*|quarter\w*|Q[1-4]|[1-4]Q|H[12]|[12]H|FY\w*|(?:19|20)\d\d"
    r"|months?|weeks?|half|seasons?|to[- ]date|YTD)\b",
    re.IGNORECASE,
)
OPENS = re.compile(r"\b(?:announc|report)\w*\b.{0,80}\bresults\b", re.IGNORECASE)
# Beside a quarter, a release can also be about a longer time. Then its lines can be of either.
LONGER = re.compile(
    r"\b(?:full|whole|entire)[- ](?:fiscal )?year\b|\bannual\b|\byears? (?:ended|ending)\b"
    r"|\byear[- ]to[- ]date\b|\b(?:six|nine|twelve|6|9|12)[- ]months?\b|\bhalf\b"
    # "For the year and the quarter ended December 31", "2026 and fourth quarter", "Q4/FY"
    r"|\b(?:years?|(?:19|20)\d\d)(?:,| and| &|/)+ ?(?:the |its )?(?:fiscal )?"
    r"(?:(?:first|second|third|fourth|last|final)[- ])?(?:quarter|Q[1-4])"
    r"|\b(?:quarter|Q[1-4]) ?/ ?(?:full )?(?:year|FY)"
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
RESPECTIVELY = re.compile(r"\brespectively\b", re.IGNORECASE)
PER_SHARE = re.compile(r"\bper (?:\w+ ){0,2}share\b|\bEPS\b", re.IGNORECASE)
KIND = re.compile(
    r"\b(?:non-gaap|adjusted|core|basic|diluted|non-?controlling|minorit\w+|pre-?tax|gross"
    r"|continuing|discontinued)\b",
    re.IGNORECASE,
)
STRICT = {"non gaap", "adjusted", "noncontrolling", "non controlling", "minority", "minorities"}
IN_QUARTERS = re.compile(
    r"\bquarter|\bthree[ -]months?\b|\b(?:1[234]|thirteen|fourteen)[ -]weeks\b"
    r"|\bQ[1-4]\b|\b[1-4]Q\b|\b3 months\b",
    re.IGNORECASE,
)
A_LONG_PART = re.compile(
    r"\b(?:two|four|five|six|seven|eight|nine|ten|eleven|[24-9]|1[01])[ -]months?\b"
    r"|\b(?!(?:1[234]|5[23]|thirteen|fourteen|fifty[- ](?:two|three))[ -]weeks)"
    r"(?:\d+|\w+(?:-\w+)?)[ -]weeks?\b"
    r"|\bperiods?\b|\bhalf\b|\bto[- ]date\b|\bYTD\b|\b[1-4]H\b|\bH[12]\b|\btrailing\b|\b[TL]TM\b",
    re.IGNORECASE,
)
# What a head may say beside its length of time and its date. "Outlook" or "pro forma" may not.
HEAD_REST = re.compile(
    rf"{MONTH}(?![a-z])|\b(?:fiscal|unaudited|audited|in|as|reported|actual|gaap|and|us"
    r"|thousands|millions|billions|dollars|except|per|share|amounts|data)\b|[\W\d_]",
    re.IGNORECASE,
)
LENGTH = re.compile(
    r"\b(?:(?:three|twelve|3|12)[ -]months?|quarters?|years?) ended\b", re.IGNORECASE
)
A_WHOLE_YEAR = re.compile(
    r"\b12[ -]months\b|\b(?:5[23]|fifty[- ](?:two|three))[ -]weeks\b"
    r"|\b(?:full|fiscal|whole)[- ]year\b|\bFY\w*|\byears? ended\b|\btwelve[ -]months?\b"
    r"|\bannual\b",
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
    r"\b(?:expect\w*|sees?|seen|will|would|could|should|may|might|forecast\w*|guid\w+|outlook|project\w*"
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
    text = ALSO_GUIDES.sub(" ", text)
    found = periods_in(text)
    rest = PERIOD.sub(" ", rest_of(QUARTERLY_DIVIDEND.sub("dividend", FULL_DATE.sub(" ", text))))
    if ANY_TIME.search(rest):
        return None  # "... and for 2026", "along with its yearly results"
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


def same_time(
    said: Said,
    sentence: str,
    held: Said,
    here: Line,
    cited: Sequence[Cited],
    beside: Sequence[Cited] = (),
) -> bool:
    """Whether code can show that the sentence tells this amount of its own time. `cited` are all
    passages of the same page that the sentence names, and `beside` those of the other pages of
    that announcement."""
    line, sentence = without_basis(here.text), without_basis(sentence)
    if is_of_the_closing(said, sentence):
        # "Up to $5 million for future milestones" is a part of the price.
        plain = re.sub(r"\bfuture\b", " ", here.earlier + line, flags=re.IGNORECASE)
        return not times_in(line) and not OTHER_TIME.search(plain)
    if RESPECTIVELY.search(line) and is_in_turn(said, sentence, held, line):
        return True
    told = times_in(rest_of(own_part(said, sentence)))
    openings = [(one.number, found) for one in cited if (found := opening_of(one.text))]
    same = openings and all(found == openings[0][1] for _, found in openings)
    at, opening = openings[0] if same else (0, None)
    # A heading over the opening line itself is the title of the whole release.
    context = [here.earlier, *(text for number, text in here.over if number > at)]
    if opening and not all(goes_with(one, named(opening, cited)) for one in context):
        opening = None
    announced = None if openings else release_of(beside)
    if announced and not all(goes_with(one, announced) for one in context):
        announced = None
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
        if A_RANGE.search(line) or (
            # The release has an outlook too, and its lines often have no verb at all.
            any(ALSO_GUIDES.search(one.text) for one in cited) and not HAS_BEEN.search(main)
        ):
            return False
        return opening is not None and is_plain(main) and covers(opening, told)
    if OTHER_TIME.search(PERIOD.sub(" ", main)) or len(own.spans) != 1:
        return False
    if own.years:  # it names its quarter, and another passage the days of that one
        known = [one for other in cited for one in periods_in(other.text) if covers(one, own)]
    else:
        # The form itself says which days the "third quarter" of its press release has.
        one = opening or announced
        known = [one] if one and covers(one, own) and not NOT_YET.search(main) else []
    return any(covers(one, told) for one in known)


def is_in_turn(said: Said, sentence: str, held: Said, line: str) -> bool:
    """ "Net income and earnings per share in 2026 were $5 million and $1.20, respectively, compared
    to $4 million and $1.00 in 2025": a year for each half. Only a total beside its amount per
    share, because of two totals nobody could tell which is which."""
    against = AGAINST.search(line)
    if not against or AGAINST.search(line, against.end()) or len(set(years_alone(sentence))) > 2:
        return False
    for begin, end in ((0, against.start()), (against.end(), len(line))):
        if not begin <= held.number.start < end:
            continue
        half = line[begin:end]
        years = years_alone(half)
        amounts = [one for one in numbers_in(half) if one.is_amount]
        per_share = held.number.scale is None
        near = said.near + sentence[said.number.end : said.number.end + 12]
        names = names_in_turn(half)
        return (
            len(years) == 1
            and said.years == {years[0]}
            and is_compared(sentence, said.number.start) == (begin > 0)
            and [one.scale is None for one in amounts] == [False, True]
            and (PER_SHARE.search(near) is not None) == per_share
            and len(names) == 2
            and same_name(near, names[per_share])
            and not (spans_in(line) or moments_in(line) or LONGER.search(half))
            and not (spans_in(sentence) or moments_in(sentence))
            and not (OTHER_TIME.search(half) or NOT_YET.search(line))
        )
    return False


def release_of(beside: Sequence[Cited]) -> Times | None:
    """What the form says that its press release is about."""
    found = [opening_of(one.text) for one in beside if OF_A_RELEASE.search(one.text)]
    return found[0] if len(found) == 1 else None


def with_its_only_year(said: Said, sentence: str, heading: str, text: str) -> Said | None:
    """ "It updated its 2026 outlook and expects 2026 sales of $5": one year, told twice. Only for
    an outlook whose heading alone has the year, and for the same thing measured."""
    is_outlook = NOT_YET.search(heading) and NOT_YET.search(sentence[: said.number.start])
    told = re.compile(r"\b(?:had|has|was|were|made|reached|reported|rose|fell|grew)\b", re.I)
    if not is_outlook or told.search(sentence) or years_alone(text) or HAS_BEEN.search(text):
        return None
    if not telling(name_words(said.near)) & telling(name_words(text)):
        return None
    if years_alone(heading) != list(set(years_alone(sentence))):
        return None
    years = set(years_alone(sentence))
    if said.years != {"?"} or len(years) != 1 or AGAINST.search(sentence):
        return None
    rest = re.sub(r"\bnow (?=expect|see|project)", "", sentence)
    if spans_in(sentence) or moments_in(sentence) or OTHER_TIME.search(rest):
        return None
    return replace(said, years=frozenset(years))


def names_in_turn(half: str) -> list[str]:
    """ "Net income" and "diluted earnings per share", before their two amounts."""
    first = next((one.start for one in numbers_in(half) if one.is_amount), 0)
    words = re.sub(r" attributable to .*?(?= and | in (?:19|20)\d\d| of | were )", "", half[:first])
    words = re.sub(r"\b(?:in (?:19|20)\d\d|were|was|of|to|with)\b|[$€£₪]", " ", words)
    return re.split(r"\band\b", words)


def same_name(near: str, name: str) -> bool:
    """All its words, and no word more that makes it another measure."""
    there, mine = name_words(name), name_words(near)
    return bool(there) and there <= mine and kinds_in(near) == kinds_in(name)


def kinds_in(text: str) -> set[str]:
    return {one.lower().replace("-", " ") for one in KIND.findall(text)}


def only_its_columns(table: str, said: Sequence[Said], sentence: str) -> str:
    """A table without the cells that the sentence cannot mean: a quarter's amount for one that it
    tells of a year, or the other way round, and another kind of profit than it names."""
    grid = Table(table)
    first = first_of(grid)
    heads = {
        column: " ".join(over(grid, first, column))
        for column in range(1, max(len(cells) for cells in grid.grid))
    }
    quarters = {at for at, head in heads.items() if IN_QUARTERS.search(head)}
    years = {
        at
        for at, head in heads.items()
        if at not in quarters
        and not A_LONG_PART.search(head)
        and (A_WHOLE_YEAR.search(head) or years_alone(head))
    }
    kinds = kinds_in(sentence)

    def is_meant(one: Said, row: int, column: int) -> bool:
        if A_LONG_PART.search(heads[column]) and not A_LONG_PART.search(sentence):
            return False
        in_quarter = bool(one.span) or THE_QUARTER.search(sentence) is not None
        if (column in quarters and not in_quarter) or (quarters and column in years and in_quarter):
            return False
        return not (kinds_in(grid.grid[row][0]) & STRICT) - kinds

    # With nothing but quarters and years, the cells left are of the right length of time. The
    # check of tables would want the word "year" beside "in 2026".
    of_a_part = spans_in(sentence) or THE_QUARTER.search(sentence)
    is_clear = quarters and years and quarters | years == set(heads) and not of_a_part
    is_clear = is_clear and has_plain_heads(grid, first, heads)
    lines = []
    for row, cells in enumerate(grid.grid):
        if is_clear and row < first:
            lines.append(" | ".join(LENGTH.sub(" ", cell) for cell in cells))
            continue
        kept = [cells[0]]
        for column, cell in enumerate(cells[1:], start=1):
            digits = {one.digits for one in numbers_in(cell) if not one.is_year}
            mine = [one for one in said if one.number.digits in digits]
            fits = not mine or any(is_meant(one, row, column) for one in mine)
            kept.append(cell if fits else "\u2013")
        lines.append(" | ".join(kept))
    return "\n".join(lines)


def first_of(grid: Table) -> int:
    """The first row with amounts. The 9 of "9 Months Ended" is none."""
    for at, cells in enumerate(grid.grid):
        words = [
            re.sub(r"\b\d+[ -](?:months?|weeks?)\b", "", cell, flags=re.I) for cell in cells[1:]
        ]
        if any(not one.is_year for cell in words for one in numbers_in(cell)):
            return at
    return len(grid.grid)


def over(grid: Table, first: int, column: int) -> list[str]:
    """The titles over a column. An empty one belongs to its left."""
    found = []
    for cells in grid.grid[:first]:
        left = [one for one in cells[1 : column + 1] if one.strip()]
        found += left[-1:] if len(cells) > column else []
    return found


def has_plain_heads(grid: Table, first: int, heads: dict[int, str]) -> bool:
    """Each column has a length of time over it, in rows as wide as the table, and the heads say
    nothing else, such as "Outlook for the year ended"."""
    width = max(len(cells) for cells in grid.grid)
    rows = [cells for cells in grid.grid[:first] if any(cell.strip() for cell in cells[1:])]
    return (
        all(len(cells) == width for cells in rows)
        and all(IN_QUARTERS.search(one) or A_WHOLE_YEAR.search(one) for one in heads.values())
        # Twelve months to September can be a fiscal year, or the last twelve.
        and not {month for cells in rows for cell in cells for _, (month, _) in moments_in(cell)}
        - {"Dec"}
        and not any(
            HEAD_REST.sub("", LENGTH.sub(" ", cell)) for cells in rows for cell in cells[1:]
        )
    )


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
    text = QUARTERLY_DIVIDEND.sub("dividend", text)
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
# Who said it, between two parts of a quotation. What follows is a sentence of its own.
SPEAKER = re.compile(
    r",[\"\u201d] (?:said|says|commented|added) [^\"\u201c\u201d;\d]{3,120}\.\s+[\"\u201c](?=[A-Z])"
)
# "A 2025 net loss of $5 million" is "a net loss of $5 million in 2025".
YEAR_FIRST = re.compile(
    r"\b(?P<one>an?) (?P<year>(?:19|20)\d\d) (?P<what>(?:[A-Za-z-]+ ){0,4}"
    r"(?:loss|profit|income|revenues?|sales|charge|gain)) of (?P<much>[$€£₪]\d[\d,]*(?:\.\d+)?"
    r"(?: (?:thousand|million|billion)\b)?)(?![\d.,]*\d)",
    re.IGNORECASE,
)
FISCAL_QUARTER = re.compile(
    r"\b(first|second|third|fourth) fiscal quarter of (?:fiscal )?(?:year )?(?=(?:19|20)\d\d\b)",
    re.IGNORECASE,
)
EPS = re.compile(r"\bEPS\b")
# "Earnings per share were $3" is "earnings were $3 per share", which the check of tables knows.
EACH_SHARE = re.compile(
    r"\bearnings per share (?P<is>was|were|of) (?P<much>[$€£₪]\d[\d,]*(?:\.\d+)?)"
    r"(?![\d.,]*\d| (?:to|thousand|million|billion)\b|\s*[-\u2013])"
    r"(?=(?:\D|(?:19|20)\d\d\b)*$)",  # the words would count for the next amount too
    re.IGNORECASE,
)
BULLET = re.compile(r"^\s*[\u2022\u25cf\u25aa\u00b7]\s*")


def value_of(digits: str) -> float:
    return float(digits.replace(",", ""))


def plainly(text: str) -> str:
    """ "$1 - $2 million" as "$1 million to $2 million", because a dash can also be a minus, and
    "up 5% (4% at constant rates)" with "up" before both. A quotation goes without its speaker."""

    def both(one: re.Match[str]) -> str:
        if value_of(one["low"]) >= value_of(one["high"]):
            return one[0]
        sign, scale = one["sign"], one["scale"]
        return f"{sign}{one['low']}{scale} to {sign}{one['high']}{scale}"

    def aside(one: re.Match[str]) -> str:
        way = "down" if one["way"].lower() in DOWNS else "up"
        return f"{one['way']}{one['by']}{one['basis'] or ''} ({way} {one['aside']}"

    text = SPEAKER.sub(". ", BULLET.sub("", text))
    text = FISCAL_QUARTER.sub(r"\1 quarter of fiscal year ", EPS.sub("earnings per share", text))
    text = YEAR_FIRST.sub(r"\g<one> \g<what> of \g<much> in \g<year>", text)
    text = EACH_SHARE.sub(r"earnings \g<is> \g<much> per share", text)
    return STEADY.sub(aside, RANGE.sub(both, text))


def one_end_of(sentence: str, cited: Sequence[str]) -> str:
    """A range that stands as it is in a source, by its lower end. Both ends are of the same thing
    then, and only the lower one has the words beside it that name it."""
    everything = " ".join(cited)

    def lower(one: re.Match[str]) -> str:
        low = re.escape(one["low"])
        there = [it for it in RANGE.finditer(everything) if it["low"] == one["low"]]
        alone = len(re.findall(rf"(?<![\d.,]){low}(?!\d|[.,]\d)", everything)) > len(there)
        same = {(it["sign"], it["high"], it["scale"].lower()) for it in there}
        if alone or same != {(one["sign"], one["high"], one["scale"].lower())}:
            return one[0]
        return f"{one['sign']}{one['low']}{one['scale']}"

    return RANGE.sub(lower, sentence)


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
