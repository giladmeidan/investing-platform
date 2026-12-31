"""Whether a sentence's numbers stand in the passages it points at, meaning the same. Pure.

A number is compared letter for letter, together with its currency, its scale ("million"), its
sign, its period, its direction and, in a table, its row. When it is not clear, the answer is no: a
sentence that is left out costs little, and a wrong number costs the owner's trust.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from floor.agents.numbers import (
    NAMED,
    ORDER,
    SPAN,
    THE_TWO,
    WORD,
    WORDS,
    NumberProblem,
    Place,
    Said,
    dates_in,
    goes_the_wrong_way,
    main_year,
    measures_in,
    numbers_in,
    said_in,
    sentences_of,
    sign_problem,
    spans_in,
    years_alone,
)
from floor.agents.tables import table_problems


def problem_with_numbers(sentence: str, places: Sequence[Place]) -> NumberProblem | None:
    """The first thing wrong with a number, a number in words or a period of the sentence."""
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
        said = [stands_in(one, sentence, place) for place in places]
        if None not in said:
            return max((why for why in said if why), key=ORDER.index, default="wrong_number")
    if goes_the_wrong_way(sentence):
        return "wrong_way"
    if not (spans_in(sentence) <= spans_in(around) and dates_in(sentence) <= dates_in(around)):
        return "wrong_period"
    for word in WORD.findall(SPAN.sub(" ", THE_TWO.sub(" ", sentence))):
        if word.lower() not in words and WORDS.get(word.lower()) not in held:
            return "wrong_number"
    return None


def stands_in(said: Said, sentence: str, place: Place) -> NumberProblem | None:
    """None when the place has this number, meaning the same."""
    if place.is_table:
        found = table_problems(said, sentence, place)
    else:
        found = [
            text_problem(said, held, years_around(place.text, start))
            for start, end in sentences_of(place.text)
            for held in said_in(place.text[start:end])
            if held.number.digits == said.number.digits
        ]
    if None in found:
        return None
    return max((one for one in found if one), key=ORDER.index, default="wrong_number")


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
    mine, theirs = measures_in(said.near), measures_in(held.near)
    if mine and theirs and not mine & theirs:
        return "wrong_name"  # sales told as a profit
    if {said.result, held.result} == {"loss", "profit"}:
        return "wrong_name"
    if sign_problem(said, there.negative):
        return "wrong_number"
    if held.years:
        if not said.years <= held.years or (number.is_amount and not said.years):
            return "wrong_period"
    elif said.years and around != said.years:
        return "wrong_period"
    if held.span and number.is_amount and said.span != held.span:
        return "wrong_period"
    return None
