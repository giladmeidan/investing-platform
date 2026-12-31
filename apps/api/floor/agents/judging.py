"""Which sentences stand: after the check by code, and after the fact checker. Pure.

The model judges the meaning. Code decides what that is worth: a "supported" counts only with words
that stand in the passage, and what does not stand after one new try is taken out.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping, Sequence

from floor.agents.checks import HANDLE, filled, problem_with
from floor.agents.material import Given, Plan
from floor.agents.numbers import ORDER, NumberProblem, Place
from floor.agents.shapes import (
    SECTIONS,
    Checked,
    Fact,
    Judged,
    Kept,
    Refused,
    Rewritten,
    Second,
    Section,
    Source,
    Verdict,
    Written,
)

MOST_QUOTES = 5
LEAST_CHARACTERS = 10  # of the quote that decides, unless it holds a number
MOST_WHY = 400  # characters of the checker's reason that are kept
# These say nothing about the sentence, so the same one may be tried again.
NO_JUDGEMENT = ("no_quote", "no_answer")
# For the analyst, who puts it right, and for the page.
CODE_SAYS: dict[NumberProblem, str] = {
    "wrong_number": "A number, or a size in words, does not stand in the passages in this form.",
    "wrong_name": "An amount does not clearly belong to what the sentence says it is.",
    "wrong_way": "Whether something rose or fell is not as in the source, or not clear.",
    "wrong_currency": "The currency of an amount is not that of the source.",
    "wrong_unit": "The scale or the unit of an amount is not that of the source.",
    "wrong_period": "An amount stands without its own year, quarter or date, or with another one "
    "than in the source.",
}
SAME_SIGN = str.maketrans(
    {"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-"}
    | {"\u2212": "-", "\u2011": "-", "|": " "}
)


def checked(
    written: Written, plan: Plan, facts: list[Fact], given: dict[str, Given]
) -> tuple[list[Checked], Counter[str]]:
    """The sentences with their sources, and why others were left out for good.

    One with a wrong number or period stays, marked with that: it goes back to the analyst with
    those that the fact checker refuses, because it is often true and only lacks its period."""
    # The writer saw only the passages that a fact points at. Any other one is a guess.
    places = {name: given[name].place for fact in facts for name in fact.passages}
    kept: list[Checked] = []
    problems: Counter[str] = Counter()
    for section in SECTIONS:
        for one in getattr(written, section):
            problem = problem_with(one.text, one.passages, places, plan.figures)
            if problem and problem not in ORDER:
                problems[problem] += 1
                continue
            new = checked_one(section, one.text, one.passages, plan, given)
            new.refused_as = problem if problem in ORDER else None
            same = next((at for at, other in enumerate(kept) if other.text == new.text), None)
            if same is None:
                kept.append(new)
            elif kept[same].refused_as and not new.refused_as:
                kept[same] = new  # the same words, this time with sources that bear them out
    return kept, problems


def checked_one(
    section: Section, written: str, passages: Sequence[str], plan: Plan, given: Mapping[str, Given]
) -> Checked:
    """A sentence with its sources, which must be there."""
    figures = [number for name in HANDLE.findall(written) for number in plan.figures[name].figures]
    names = list(dict.fromkeys(passages))
    sources = [Source(text_id=given[name].text_id, passage=given[name].number) for name in names]
    sources += [Source(figure_id=number) for number in dict.fromkeys(figures)]
    return Checked(
        section=section,
        text=filled(written, plan.figures),
        sources=sources,
        written=written,
        passages=names,
    )


def as_it_stands(text: str) -> str:
    """The models see "&lt;" for "<", and copy it so."""
    return text.replace("&lt;", "<")


def plain(text: str) -> str:
    """Without what a copy may change: spaces, the lines of a table, the form of a sign."""
    return " ".join(as_it_stands(text).translate(SAME_SIGN).split()).casefold()


def stands_in(quote: str, text: str) -> bool:
    words = plain(quote).strip(" .,;:\"'")
    if not words:
        return False
    # Whole words and whole numbers only: "$1" is not in "$1.2", nor "5%" in "-5%".
    sign = "(?<!-)" if re.match(r"[$€£₪¥]?\d", words) else ""
    whole = rf"(?<!\w)(?<!\d[.,]){sign}{re.escape(words)}(?!\w)(?![.,]\d)"
    return re.search(whole, plain(text)) is not None


def decides(quote: str) -> bool:
    """One word, or two small ones, stand nearly anywhere. They may only come beside another
    quote, such as the title of a column."""
    words = plain(quote)
    return " " in words and (len(words) >= LEAST_CHARACTERS or any(map(str.isdigit, words)))


def quotes_stand(quotes: Sequence[str], places: Sequence[Place]) -> bool:
    """Every quote is there, and one that decides is in a passage itself, not above a table."""
    if not 0 < len(quotes) <= MOST_QUOTES:
        return False
    there = [any(stands_in(one, place.text) for place in places) for one in quotes]
    above = [any(stands_in(one, place.before) for place in places) for one in quotes]
    enough = any(a and decides(one) for a, one in zip(there, quotes, strict=True))
    return enough and all(a or b for a, b in zip(there, above, strict=True))


def judged(verdict: Verdict, places: Sequence[Place]) -> Judged:
    quotes = [as_it_stands(one) for one in verdict.quotes]
    why = "".join(one for one in as_it_stands(verdict.why) if one.isprintable())[:MOST_WHY]
    if quotes_stand(quotes, places):
        finding = "advice" if verdict.advice else verdict.judgement
        return Judged(finding=finding, why=why, quotes=quotes)
    # An answer with an invented quote does not count, whatever it says.
    if verdict.advice or verdict.judgement == "supported":
        return Judged(finding="advice" if verdict.advice else "no_quote", why=why, quotes=[])
    return Judged(finding=verdict.judgement, why=why, quotes=[])


def to_judge(sentences: Sequence[Checked]) -> list[int]:
    """Which sentences the fact checker gets. One without a passage holds only our own figures and
    words that code knows, so code has checked all of it. One that code refused needs no judge."""
    return [at for at, one in enumerate(sentences) if one.passages and not one.refused_as]


def judgement_of(sentences: Sequence[Checked], first: Sequence[Judged]) -> dict[int, Judged]:
    """What was found on each sentence, by the fact checker or by code."""
    found = dict(zip(to_judge(sentences), first, strict=True))
    for at, one in enumerate(sentences):
        if one.refused_as:
            found[at] = Judged(finding="by_code", why=CODE_SAYS[one.refused_as], quotes=[])
    return dict(sorted(found.items()))


def refused(sentences: Sequence[Checked], first: Sequence[Judged]) -> list[tuple[int, Judged]]:
    found = judgement_of(sentences, first)
    return [(at, one) for at, one in found.items() if one.finding != "supported"]


def second_tries(
    answer: Rewritten | None,
    sentences: Sequence[Checked],
    rejected: Sequence[tuple[int, Judged]],
    plan: Plan,
    given: Mapping[str, Given],
) -> list[Second]:
    """One for each rejected sentence, after the check by code."""
    new = {one.id: one for one in reversed(answer.sentences)} if answer else {}
    tries = []
    for at, found in rejected:
        old, one = sentences[at], new.get(id_of(at))
        if one is None or not one.text:
            tries.append(Second(at=at, text=None, sentence=None))
            continue
        # It saw only the passages and the figures of the old sentence. Any other one is a guess.
        # The check itself needs all figures, to know which one is the latest.
        places = {name: given[name].place for name in old.passages}
        guessed = set(HANDLE.findall(one.text)) - set(HANDLE.findall(old.written))
        if guessed or problem_with(one.text, one.passages, places, plan.figures):
            text = one.text[:MOST_WHY] if one.text.isprintable() else ""
            tries.append(Second(at=at, text=text, sentence=None, finding="by_code"))
            continue
        text = filled(one.text, plan.figures)
        same = text == old.text and set(one.passages) == set(old.passages)
        if same and found.finding not in NO_JUDGEMENT:
            tries.append(Second(at=at, text=text, sentence=None, finding="unchanged"))
            continue
        sentence = checked_one(old.section, one.text, one.passages, plan, given)
        tries.append(Second(at=at, text=text, sentence=sentence))
    return tries


def id_of(at: int) -> str:
    """How the analyst knows a rejected sentence."""
    return f"S{at + 1}"


def again(tries: Sequence[Second]) -> list[Checked]:
    """The new sentences that the fact checker gets."""
    return [one.sentence for one in tries if one.sentence and one.sentence.passages]


def settled(
    sentences: Sequence[Checked],
    first: Sequence[Judged],
    tries: Sequence[Second],
    last: Sequence[Judged],
) -> tuple[list[Kept], list[Refused]]:
    """What stands in the file, and what the fact checker did not let stand. It never asks for a
    third try."""
    by_place = judgement_of(sentences, first)
    second = {one.at: one for one in tries}
    asked = [one.at for one in tries if one.sentence and one.sentence.passages]
    judged_again = dict(zip(asked, last, strict=True))
    if second.keys() != {at for at, _ in refused(sentences, first)}:
        raise ValueError("a sentence that did not stand has no second try")
    kept: list[Kept] = []
    out: list[Refused] = []
    standing = {
        one.text
        for at, one in enumerate(sentences)
        if at not in by_place or by_place[at].finding == "supported"
    }
    for at, sentence in enumerate(sentences):
        found = by_place.get(at)
        if found is None or found.finding == "supported":
            kept.append(Kept(sentence=sentence, quotes=found.quotes if found else []))
            continue
        new = second[at]
        result, why = new.finding, ""
        quotes: list[str] = []
        if new.sentence:
            if (once_more := judged_again.get(at)) and once_more.finding != "supported":
                result, why = once_more.finding, once_more.why
            elif new.sentence.text in standing:
                result = "double"
            else:
                quotes = once_more.quotes if once_more else []
        stands = new.sentence is not None and result is None
        if stands and new.sentence:
            standing.add(new.sentence.text)
            kept.append(Kept(sentence=new.sentence, quotes=quotes))
            if new.sentence.text == sentence.text:
                continue  # nobody had judged it the first time, so nothing was corrected
        out.append(
            Refused(
                sentence=sentence,
                first=found,
                rewritten=new.text,
                second=result,
                second_why=why,
                kept_as=len(kept) if stands else None,
            )
        )
    return kept, out
