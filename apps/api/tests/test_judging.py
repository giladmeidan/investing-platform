"""What code makes of the fact checker's answers."""

from __future__ import annotations

import pytest

from floor.agents.checks import problem_with
from floor.agents.judging import (
    again,
    checked,
    judged,
    quotes_stand,
    refused,
    second_tries,
    settled,
    to_judge,
)
from floor.agents.material import Given, Plan
from floor.agents.numbers import Place
from floor.agents.shapes import (
    Checked,
    Fact,
    Figure,
    Judged,
    Judgement,
    Rewrite,
    Rewritten,
    Sentence,
    Source,
    Verdict,
    Written,
)

TEXT = Place(
    "We rely on one supplier for \u201cmost\u201d screens. Sales were $1.25 billion, "
    "less than <1% of sales abroad, with -5% growth."
)
TABLE = Place(
    " | 2025 | 2024\nServices | $109,158 | $96,169", is_table=True, before="(In millions)"
)


@pytest.mark.parametrize(
    ("quotes", "stand"),
    [
        (["rely on one supplier"], True),
        (['We rely on one supplier for "most" screens.'], True),  # another form of the sign
        (["WE  RELY on one"], True),
        (["Services | $109,158"], True),
        (["Services $109,158", "In millions"], True),
        (["In millions"], False),  # only above the table
        (["rely on two suppliers"], False),
        (["rely on one supplier", "and it may fail"], False),  # one of them is invented
        (["supplier"], False),  # one word stands anywhere
        (["on one"], False),
        (["Services | $109,158", "2025"], True),  # with the title of its column
        (["Services | $109,158", "2026"], False),
        (["less than &lt;1% of sales"], True),  # as the model saw it
        (["5% growth"], False),  # "-5% growth"
        (["Sales were $1"], False),  # "$1.25"
        (["ely on one supplier"], False),
        (["rely on one ... screens"], False),
        ([], False),
        ([""], False),
        (["on one"] * 6, False),
    ],
)
def test_a_quote_must_stand_in_the_passage(quotes: list[str], stand: bool) -> None:
    assert quotes_stand(quotes, [TEXT, TABLE]) is stand


@pytest.mark.parametrize(
    ("judgement", "advice", "quote", "finding"),
    [
        ("supported", False, "rely on one supplier", "supported"),
        ("supported", False, "rely on ten suppliers", "no_quote"),
        ("supported", True, "rely on one supplier", "advice"),
        ("supported", True, "nowhere at all", "advice"),
        ("partly", False, "rely on one supplier", "partly"),
        ("partly", False, "nowhere at all", "partly"),
        ("not_supported", False, "nowhere at all", "not_supported"),
    ],
)
def test_what_an_answer_is_worth(
    judgement: Judgement, advice: bool, quote: str, finding: str
) -> None:
    answer = Verdict(quotes=[quote], why="Because\u202e.", judgement=judgement, advice=advice)
    found = judged(answer, [TEXT])
    assert (found.finding, found.why) == (finding, "Because.")
    assert found.quotes == ([quote] if quote.startswith("rely on one") else [])


GIVEN = {
    "A1": Given(1, 1, "text", Place("It has 40 shops. One supplier makes its screens.")),
    "A2": Given(1, 2, "text", Place("It has 50 plants.")),
}
FIGURES = {
    "F1": Figure(
        measure="sales", shown="USD 1.0 million (FY 2025)", value="1", end="2025-12-31", figures=[7]
    )
}
PLAN = Plan(company="Any", texts=[], pieces=[], figures=FIGURES, withheld=0)
NO = Judged(finding="not_supported", why="No.", quotes=[])
YES = Judged(finding="supported", why="Yes.", quotes=["It has 40 shops"])


def one(text: str, *passages: str) -> Checked:
    return Checked(
        section="business",
        text=text,
        sources=[Source(text_id=1, passage=1)],
        written=text,
        passages=list(passages),
    )


OLD = [one("It has shops.", "A1"), one("Sales were {F1}."), one("It is great.", "A1")]


@pytest.mark.parametrize(
    ("text", "passages", "finding", "asked"),
    [
        ("It has 40 shops.", ["A1"], None, True),
        ("It has 41 shops.", ["A1"], "by_code", False),
        ("It has 50 plants.", ["A2"], "by_code", False),  # a passage that it did not get
        ("It is great.", ["A1"], "unchanged", False),
        ("Buy the shares.", ["A1"], "by_code", False),
        ("Sales were {F1}.", [], "by_code", False),  # a figure that it did not get
        ("", [], None, False),
    ],
)
def test_the_second_try(text: str, passages: list[str], finding: str | None, asked: bool) -> None:
    answer = Rewritten(sentences=[Rewrite(id="S3", text=text, passages=passages)])
    [found] = second_tries(answer, OLD, [(2, NO)], PLAN, GIVEN)
    assert found.finding == finding
    assert len(again([found])) == asked


def test_a_figure_of_the_old_sentence_may_stay() -> None:
    old = [one("Sales were {F1}, and it is great.", "A1")]
    answer = Rewritten(sentences=[Rewrite(id="S1", text="Sales were {F1}.", passages=[])])
    [found] = second_tries(answer, old, [(0, NO)], PLAN, GIVEN)
    assert found.finding is None and found.sentence and not again([found])


@pytest.mark.parametrize("passages", [[], ["A1"]])
@pytest.mark.parametrize(
    ("text", "stands"),
    [
        ("In the latest year sales were {F3}.", False),
        ("Sales in the last full year were {F3}.", False),
        ("Sales were {F3}.", True),
    ],
)
def test_the_second_try_cannot_call_an_old_year_the_latest(
    text: str, stands: bool, passages: list[str]
) -> None:
    before = FIGURES["F1"].model_copy(
        update={"shown": "USD 0.9 million (FY 2024)", "end": "2024-12-31"}
    )
    plan = PLAN.model_copy(update={"figures": FIGURES | {"F3": before}})
    old = one("Sales in the latest year were {F3}.", *passages)
    answer = Rewritten(sentences=[Rewrite(id="S1", text=text, passages=passages)])
    [found] = second_tries(answer, [old], [(0, NO)], plan, GIVEN)
    assert found.finding == (None if stands else "by_code")


def test_the_same_sentence_may_be_asked_again_when_nobody_judged_it() -> None:
    answer = Rewritten(sentences=[Rewrite(id="S3", text="It is great.", passages=["A1"])])
    lost = Judged(finding="no_answer", why="", quotes=[])
    assert len(again(second_tries(answer, OLD, [(2, lost)], PLAN, GIVEN))) == 1


def test_what_code_refuses_for_a_number_waits_for_the_analyst_and_other_things_do_not() -> None:
    facts = [Fact(about="business", text="Any.", passages=["A1", "A2"])]
    ninety, plants = "It has 90 shops.", "It has 50 plants."

    def write(*business: tuple[str, str]) -> Written:
        said = [Sentence(text=text, passages=[name]) for text, name in business]
        return Written(business=said, earning=[], changes=[], risks=[])

    sentences, left_out = checked(
        write((ninety, "A1"), ("Buy the shares.", "A1"), ("It has shops.", "A9")),
        PLAN,
        facts,
        GIVEN,
    )
    assert [(one.text, one.refused_as) for one in sentences] == [(ninety, "wrong_number")]
    assert dict(left_out) == {"advice": 1, "no_such_source": 1}
    assert to_judge(sentences) == []
    [(at, found)] = refused(sentences, [])
    assert (at, found.finding) == (0, "by_code")

    # The same words with the right source stand, whichever comes first.
    for said in ([(plants, "A1"), (plants, "A2")], [(plants, "A2"), (plants, "A1")]):
        [sentence], _ = checked(write(*said), PLAN, facts, GIVEN)
        assert (sentence.passages, sentence.refused_as) == (["A2"], None)


def test_what_stands_and_what_does_not() -> None:
    answer = Rewritten(
        sentences=[
            Rewrite(id="S3", text="It has 40 shops.", passages=["A1"]),
            Rewrite(id="S9", text="It has 40 shops.", passages=["A1"]),  # nobody asked for it
        ]
    )
    tries = second_tries(answer, OLD, [(0, NO), (2, NO)], PLAN, GIVEN)
    kept, out = settled(OLD, [NO, NO], tries, [YES])
    assert [each.sentence.text for each in kept] == ["Sales were {F1}.", "It has 40 shops."]
    assert [(each.rewritten, each.second, each.kept_as) for each in out] == [
        (None, None, None),
        ("It has 40 shops.", None, 2),
    ]
    kept, out = settled(OLD, [NO, NO], tries, [NO])
    assert len(kept) == 1 and [each.kept_as for each in out] == [None, None]


def test_a_sentence_that_only_needed_asking_again_was_not_corrected() -> None:
    old = [one("It has 40 shops.", "A1")]
    lost = Judged(finding="no_quote", why="", quotes=[])
    answer = Rewritten(sentences=[Rewrite(id="S1", text="It has 40 shops.", passages=["A1"])])
    kept, out = settled(old, [lost], second_tries(answer, old, [(0, lost)], PLAN, GIVEN), [YES])
    assert (len(kept), out) == (1, [])


def test_the_same_sentence_does_not_stand_twice() -> None:
    old = [one("It has 40 shops.", "A1"), one("It is great.", "A1")]
    answer = Rewritten(sentences=[Rewrite(id="S2", text="It has 40 shops.", passages=["A1"])])
    kept, [out] = settled(old, [YES, NO], second_tries(answer, old, [(1, NO)], PLAN, GIVEN), [YES])
    assert len(kept) == 1 and (out.second, out.kept_as) == ("double", None)


def test_a_missing_answer_is_never_taken_for_a_yes() -> None:
    with pytest.raises(ValueError):
        settled(OLD, [YES], [], [])
    tries = second_tries(
        Rewritten(sentences=[Rewrite(id="S3", text="It has 40 shops.", passages=["A1"])]),
        *(OLD, [(2, NO)], PLAN, GIVEN),
    )
    with pytest.raises(ValueError):
        settled(OLD, [YES, NO], tries, [])
    with pytest.raises(ValueError):
        settled(OLD, [YES, NO], [], [])


@pytest.mark.parametrize("said", ["One-fourth of its shops are new.", "A fourth of its shops."])
def test_a_fourth_is_a_quarter(said: str) -> None:
    thirds, quarter = (
        Place("A third of its shops are new."),
        Place("A quarter of its shops is new."),
    )
    assert problem_with(said, ["A"], {"A": thirds}, {}) == "wrong_number"
    assert problem_with(said, ["A"], {"A": quarter}, {}) is None
