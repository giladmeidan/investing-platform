"""Whether a sentence's numbers stand in the passages it points at, meaning the same. Pure.

A number is compared letter for letter, together with its currency, its scale ("million"), its
sign, its period, its direction and, in a table, its row. When it is not clear, the answer is no: a
sentence that is left out costs little, and a wrong number costs the owner's trust.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Sequence

from floor.agents.numbers import (
    CHANGED,
    COMPARED,
    NAMED,
    ORDER,
    POINT,
    SEASON,
    SPAN,
    THE_TWO,
    UNCLEAR,
    WORD,
    WORDS,
    NumberProblem,
    Place,
    Said,
    dates_in,
    fractions_in,
    goes_the_wrong_way,
    has_strange_rate,
    main_year,
    measures_in,
    moments_in,
    numbers_in,
    said_in,
    same_moment,
    sentences_of,
    sign_problem,
    spans_in,
    years_alone,
)
from floor.agents.tables import table_problems

FISCAL = re.compile(r"\bfiscal (?:year )?((?:19|20)\d\d)\b", re.IGNORECASE)


def problem_with_numbers(
    sentence: str, places: Sequence[Place], open_time: bool = False
) -> NumberProblem | None:
    """The first thing wrong with a number, a number in words or a period of the sentence.

    `open_time`: a press release gives the period once, in its first lines, and the amounts in
    lines of their own. Then an amount whose own line names no other period is let through, for a
    fact checker that reads the passages together. Every period of the sentence must still stand
    in one of them."""
    everything = "\n".join(place.text for place in places)
    around = "\n".join([everything, *(place.before for place in places if place.is_table)])
    held = {one.digits for one in numbers_in(everything)}
    years = {one.digits for one in numbers_in(around)}
    words = set(re.findall(r"\w+", everything.lower()))
    digits = {number: word for word, number in WORDS.items()}
    for one in said_in(sentence):
        number = one.number
        if number.is_year:
            if number.digits not in years:
                return "wrong_period"
            continue
        if number.digits in digits and not number.is_amount and digits[number.digits] in words:
            continue  # "5 countries" for "five countries"
        if not number.is_amount and (name := NAMED.search(one.before)):
            if re.search(rf"\b{name[0]}{number.digits}\b", everything):
                continue
        if size := re.match(r"\s?(?:mm|nm)\b", sentence[number.end :]):  # "300mm wafers" is a name
            if re.search(
                rf"(?<![\d.,]){re.escape(number.digits)}\s?{size[0].strip()}\b", everything
            ):
                continue
        said = [stands_in(one, sentence, place, open_time) for place in places]
        if None not in said:
            return max((why for why in said if why), key=ORDER.index, default="wrong_number")
    if not fractions_in(sentence) <= fractions_in(everything):
        return "wrong_number"
    if not seasons_in(sentence) <= seasons_in(around) or has_strange_rate(sentence, around):
        return "wrong_period"
    if goes_the_wrong_way(sentence):
        return "wrong_way"
    if not (spans_in(sentence) <= spans_in(around) and dates_in(sentence) <= dates_in(around)):
        return "wrong_period"
    for word in WORD.findall(SPAN.sub(" ", THE_TWO.sub(" ", sentence))):
        if word.lower() not in words and WORDS.get(word.lower()) not in held:
            return "wrong_number"
    return None


def stands_in(
    said: Said, sentence: str, place: Place, open_time: bool = False
) -> NumberProblem | None:
    """None when the place has this number, meaning the same."""
    if place.is_table:
        found = table_problems(said, sentence, place)
    else:
        found = []
        for start, end in sentences_of(place.text):
            line = place.text[start:end]
            for held in said_in(line):
                if held.number.digits != said.number.digits:
                    continue
                problem = text_problem(
                    said, held, years_around(place.text, start)
                ) or moment_problem(said, held, place.text, start)
                if problem == "wrong_period" and open_time and is_open(said, sentence, held, line):
                    problem = None
                found.append(problem)
    if None in found:
        return None
    return max((one for one in found if one), key=ORDER.index, default="wrong_number")


def is_open(said: Said, sentence: str, held: Said, line: str) -> bool:
    """Whether the line of the passage leaves open of when its number is. It does not when it names
    another time than the sentence, or when the sentence names none."""
    if not (years_alone(sentence) or spans_in(sentence)):
        return False
    # In "$5, compared with $4 in 2024" the line says nothing of when the $5 is.
    until = COMPARED.search(line, held.number.end)
    own = until is None or any(
        one.number.is_year
        and (
            one.number.start < held.number.start
            or held.number.end < one.number.start < until.start()
        )
        for one in said_in(line)
    )
    theirs = held.years - UNCLEAR if own else set()
    mine = said.years - UNCLEAR or set(years_alone(sentence))
    if theirs and not theirs & (mine | fiscal_of(mine, line)):
        return False
    if said.span and held.span and said.span != held.span:
        # "The quarter ended June 30" can be the second one.
        both = sorted([said.span, held.span], key=lambda one: one != "three months")
        if both[0] != "three months" or not both[1].endswith("quarter"):
            return False
    return not (said.moments and held.moments) or any(
        same_moment(one, other) for one in said.moments for other in held.moments
    )


def fiscal_of(years: Collection[str], line: str) -> set[str]:
    """A quarter that ended in October 2025 can be of fiscal 2026."""
    return {named for named in FISCAL.findall(line) if str(int(named) - 1) in years}


def seasons_in(text: str) -> set[str]:
    return {one.lower() for one in SEASON.findall(text)}


def moment_problem(said: Said, held: Said, text: str, start: int) -> NumberProblem | None:
    """June's debt is not March's."""
    there = held.moments
    if not there and not held.years:
        # It names no time of its own, so it is of the one named last, or later the only one.
        before = [one for at, one in moments_in(text) if at < start]
        everywhere = {one for _, one in moments_in(text)}
        there = frozenset(before[-1:] or (everywhere if len(everywhere) == 1 else ()))
    if said.moments:
        fits = any(same_moment(one, other) for one in said.moments for other in there)
        return None if fits else "wrong_period"
    # Without its day an amount "as of March 31" could be that of June 30.
    points = {one for at, one in moments_in(text) if POINT.search(text[:at])}
    is_one = held.moments and held.moments <= points and len(points) > 1
    return "wrong_period" if is_one and said.number.is_amount else None


def years_around(text: str, start: int) -> set[str]:
    """For a sentence that names no year: the year that the nearest one before it is about, or
    the only one in the passage."""
    for begin, end in reversed(sentences_of(text)):
        if begin < start and (found := main_year(numbers_in(text[begin:end]), text[begin:end])):
            return {found}
    return set(years_alone(text))


def text_problem(said: Said, held: Said, around: set[str]) -> NumberProblem | None:
    number, there = said.number, held.number
    if number.currency != there.currency:
        return "wrong_currency"
    if (number.scale, number.unit) != (there.scale, there.unit):
        return "wrong_unit"
    if {said.way, held.way} == {"up", "down"}:
        return "wrong_way"
    if held.is_change and not said.way and not number.unit:
        return "wrong_name"  # by how much it moved, not how much it is
    if held.is_change and held.way and not said.way and number.unit == "percent":
        if not CHANGED.search(f"{said.near} {said.after}"):
            return "wrong_way"  # "tumbled 8%": the check knows no such word
    mine, theirs = measures_in(said.near), measures_in(held.near)
    if mine and theirs and not mine & theirs:
        return "wrong_name"  # sales told as a profit
    if {said.result, held.result} == {"loss", "profit"}:
        return "wrong_name"
    if sign_problem(said, there.negative):
        return "wrong_number"
    if held.years:
        # Two that nobody can place are not the same.
        if (
            "?" in said.years
            or not said.years <= held.years
            or (number.is_amount and not said.years)
        ):
            return "wrong_period"
    elif said.years and around != said.years:
        return "wrong_period"
    if said.basis and held.basis and said.basis != held.basis:
        return "wrong_period"
    if held.span and number.is_amount and said.span != held.span:
        return "wrong_period"
    return None
