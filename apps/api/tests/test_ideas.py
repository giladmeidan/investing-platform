"""What code decides about an idea: the test that would prove it wrong, and which words stand."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest

from floor.agents.ideas.checking import (
    NothingLeft,
    Sorter,
    all_looked,
    answered,
    drafted,
    looked_at,
    lost_points,
    must_stand,
    view_problem,
    views_to_judge,
)
from floor.agents.ideas.material import Held, given_to_all, names_of
from floor.agents.ideas.models import IdeaSentence, IdeaSource
from floor.agents.ideas.page import old_profit
from floor.agents.ideas.prompts import material_lines
from floor.agents.ideas.prompts import test_words as words_of
from floor.agents.ideas.shapes import (
    Answer,
    Case,
    Event,
    GivenFact,
    IdeaPlan,
    Known,
    KnownValue,
    LoggedPrice,
    Look,
    Looked,
    NewsUsed,
    Point,
    Ruling,
    Statement,
    WrongIf,
)
from floor.agents.ideas.wrong_if import Rules, known_price, made
from floor.agents.material import Given
from floor.agents.numbers import Place
from floor.agents.shapes import Figure, Sentence
from floor.companies.models import Figure as StoredFigure

TODAY = date(2026, 6, 10)
RULES = Rules(92, 1096, 7, 2, 50, Decimal("0.5"), 120)


def known(measure: Any, span: Any, *values: str, label: str = "FY 2025", took: int = 40) -> Known:
    end = date(2025, 12, 31) if span == "year" else date(2026, 3, 31)
    return Known(
        measure=measure,
        span=span,
        currency=None if measure in ("sales_growth", "operating_margin") else "USD",
        values=[
            KnownValue(
                label=label if at == 0 else f"older {at}",
                end=end - timedelta(days=365 * at),
                value=Decimal(value),
                filed_on=end + timedelta(days=took - 365 * at),
            )
            for at, value in enumerate(values)
        ],
    )


KNOWN = [
    known("closing_price", "day", "150", "90", "180"),
    known("sales", "year", "2000000000", "1800000000"),
    known("sales", "quarter", "500000000", "450000000", label="Q1 2026"),
    known("sales_growth", "year", "0.111", "0.05"),
    known("operating_margin", "year", "0.22", "0.10"),
    known("net_profit", "year", "-50000000", "20000000"),
    known("operating_cash_flow", "year", "100000000"),
]


def wrong(measure: Any, span: Any, percent: float, by: str = "2027-12-31") -> WrongIf:
    return WrongIf(measure=measure, span=span, percent=percent, by=by)


@pytest.mark.parametrize(
    ("one", "words"),
    [
        (
            wrong("closing_price", "day", -20),
            "price is below USD 120.00 by 31 December 2027 (now USD 1",
        ),
        (wrong("sales", "year", -10), "sales of a year are below USD 1,800.0 million by"),
        (wrong("sales_growth", "year", 8.5), "sales growth of a year is below 8.5% by"),
        (wrong("net_profit", "year", -50), "is below USD −75.0 million by"),
    ],
)
def test_code_works_out_the_value(one: WrongIf, words: str) -> None:
    test = made(one, KNOWN, "long", TODAY, RULES)
    assert not isinstance(test, str), test
    assert words in words_of(test)


@pytest.mark.parametrize(
    ("one", "why"),
    [
        (wrong("operating_profit", "year", -10), "does not report"),
        (wrong("sales", "day", -10), "does not report"),
        (wrong("closing_price", "day", -20, "soon"), "has no day"),
        (wrong("closing_price", "day", -20, "2026-06-12"), "not inside the time frame"),
        (wrong("closing_price", "day", -20, "2036-06-12"), "not inside the time frame"),
        (wrong("sales", "year", -10, "2026-12-31"), "may only come by 2027-02-09"),
        (wrong("sales", "quarter", -10, "2026-08-01"), "may only come by 2026-08-09"),
        (wrong("closing_price", "day", 20), "must be a fall"),
        (wrong("closing_price", "day", 0), "must be a fall"),
        (wrong("closing_price", "day", -60), "must be a fall"),
        (wrong("closing_price", "day", -0.01), "must be a fall"),
        (wrong("operating_margin", "year", 21.9), "less than one percentage point"),
        (wrong("closing_price", "day", float("nan")), "no usable percentage"),
        (wrong("sales_growth", "year", 12), "met already"),
        (wrong("operating_margin", "year", 1), "far below anything"),
        (wrong("operating_cash_flow", "year", -10), "no past"),
    ],
)
def test_a_test_that_says_nothing_is_refused(one: WrongIf, why: str) -> None:
    said = made(one, KNOWN, "long", TODAY, RULES)
    assert isinstance(said, str) and why in said


def test_a_short_idea_has_less_time() -> None:
    late = wrong("closing_price", "day", -20, "2026-10-10")
    assert "not inside the time frame that ends on 2026-09-10" in str(
        made(late, KNOWN, "short", TODAY, RULES)
    )


def test_after_a_third_quarter_the_next_one_comes_in_the_new_year() -> None:
    third = known("sales", "quarter", "500", "450", label="Q3 2025")
    third.values[0].end, third.values[0].filed_on = date(2025, 9, 30), date(2025, 11, 1)
    today = date(2025, 11, 10)
    early = made(wrong("sales", "quarter", -5, "2026-03-01"), [third], "long", today, RULES)
    assert "may only come by 2026-05-02" in str(early)


def test_the_past_of_the_price_is_its_lowest_and_highest() -> None:
    logged = LoggedPrice(value=Decimal(150), currency="USD", day=TODAY, source="Fake")
    prices = [(TODAY - timedelta(days=at), Decimal(v)) for at, v in ((900, 9), (20, 140), (0, 150))]
    past = known_price(prices, logged, TODAY - timedelta(days=365))
    assert past and [one.value for one in past.values] == [150, 140, 150]
    assert known_price([], logged, TODAY) is None


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("That suggests that buyers stay.", None),
        ("It could rise by 20%.", "number"),
        ("It could rise by a third.", "number"),
        ("It could rise twentyfold, by twenty times.", "number"),
        ("Sales were {F1}.", "odd_text"),
        ("", "odd_text"),
        ("x" * 1000, "odd_text"),
        ("Our price target stays.", "banned"),
        ("This is guaranteed to pay off.", "banned"),
        ("You should buy it.", "banned"),
        ("The owner should wait.", "banned"),
        ("The share is a strong buy.", "banned"),
        ("That would leave the owner with less.", None),
        ("We say so with high conviction.", "banned"),
        ("Buy the shares now, before others see it.", "banned"),
        ("This is a must-buy.", "banned"),
        ("Accumulate the stock on weakness.", "banned"),
        ("The share price will certainly go up a lot.", "banned"),
        ("Buyers could stay away, which would hurt.", None),
        ("To survive the winter the company must have a new loan.", None),
        ("The fact checker has to answer that it is a view.", "odd_text"),
        ("The answer to only_a_view is true.", "odd_text"),
        ("It is late, which this sentence only judges.", "odd_text"),
        ("Rivals could answer with lower prices.", None),
        ("The company would have to answer for it in court.", None),
        ("Rate cuts would take away part of its income.", None),
        ("Short delays would already hurt.", None),
        ("Buy-backs could support the share.", None),
        ("A must have for every owner.", "banned"),
        ("Demand is strong, so sell nothing and buy more.", None),  # for the fact checker
        ("Short the stock.", "banned"),
        ("Sell.", "banned"),
    ],
)
def test_words_that_no_card_may_say(text: str, problem: str | None) -> None:
    assert view_problem(text) == problem


def test_the_challenger_may_count_points_but_name_no_figure() -> None:
    assert view_problem("Two of three points fail.") == "number"
    assert view_problem("Two of three points fail.", "verdict") is None
    for text in (
        "It leaves out the bad half of its passage.",
        "The point leaves out the bad half of its own passage.",
        "All three points hold.",
        "None of the four holds.",
        "Two of the three weak points stay open.",
    ):
        assert view_problem(text, "answers") is None, text
    for text in (
        "Sales fell 3%.",
        "It could double.",
        "It could rise by a third.",
        "It would lose half of its sales.",
        "The other half of its sales is at risk.",
        "Two thirds of its profit hang on one customer.",
        "The margin fell five percent.",
        "The margin fell two points.",
        "The loan is ten million dollars more than its cash.",
    ):
        assert view_problem(text, "verdict") == "number"


def test_a_test_of_a_short_idea_waits_for_its_event() -> None:
    early = wrong("closing_price", "day", -20, "2026-07-01")
    said = made(early, KNOWN, "short", TODAY, RULES, date(2026, 8, 3))
    assert "before the event of 2026-08-03" in str(said)
    after = wrong("closing_price", "day", -20, "2026-08-04")
    assert not isinstance(made(after, KNOWN, "short", TODAY, RULES, date(2026, 8, 3)), str)


# --- The answers of the writers

TEXTS = {
    "A1": "It has 40 shops and one supplier.",
    "B1": "The court decides on 3 August 2026.",
    "B2": "It hopes for a decision on August 9.",
    "B3": "The dividend is paid on 15 July 2026. A new shop opens on 30 July 2026.",
    "B4": "The court heard the case on 14 July 2025. It expects higher sales in 2026.",
    "B5": "The court heard the case on July 14.",
}
PLAN = IdeaPlan(
    company="Example",
    today=TODAY,
    file_id=1,
    texts=[],
    news=[],
    facts=[],
    figures={
        "F1": Figure(
            measure="sales",
            shown="USD 2.00 billion (FY 2025)",
            value="2000000000",
            end="2025-12-31",
            figures=[7],
        ),
    },
    statements={"P1": Statement(text="One share cost USD 150.00.", figures=[])},
    known=KNOWN,
    price=LoggedPrice(value=Decimal(150), currency="USD", day=TODAY, source="Fake"),
    withheld=0,
    unseen=[],
)
GIVEN = {name: Given(5, int(name[1:]), "text", Place(text)) for name, text in TEXTS.items()}
SHOPS = Sentence(text="It has 40 shops.", passages=["A1"])
COURT = Sentence(text="The court decides on 3 August 2026.", passages=["B1"])


def sorter(seen: tuple[str, ...] = tuple(TEXTS)) -> Sorter:
    return Sorter(PLAN, GIVEN, seen, {"B": 1})


def case(**more: Any) -> Case:
    base = Case(
        idea=True,
        reason=Point(facts=[], view=""),
        frame="long",
        title="Its shops",
        event=Event(text="", passages=[], on=""),
        points=[Point(facts=[SHOPS], view="That suggests that buyers stay.")],
        movers=[Point(facts=[COURT], view="A win would help.")],
        tests=[wrong("closing_price", "day", -20)],
        watch=["The supplier leaves."],
    )
    return base.model_copy(update=more)


def test_a_fact_needs_a_source_that_the_writer_saw() -> None:
    one = sorter(("A1",))
    texts = [
        SHOPS,
        COURT,
        Sentence(text="It has 41 shops.", passages=["A1"]),
        Sentence(text="It has shops.", passages=[]),
        Sentence(text="Sales were {F1}.", passages=[]),
        Sentence(text="Sales were {F9}.", passages=[]),
        Sentence(text="{P1}", passages=[]),
        Sentence(text="{P2}", passages=[]),
        Sentence(text="One share cost {P1}", passages=["A1"]),
    ]
    items = one.points("case", [Point(facts=[text], view="Good.") for text in texts])
    assert [(item.point, item.text) for item in items if item.kind != "view"] == [
        (1, "It has 40 shops."),
        (2, "Sales were USD 2.00 billion (FY 2025)."),
        (3, "One share cost USD 150.00."),
    ]
    assert one.left_out == 6


def test_an_announcement_is_another_source_than_a_report() -> None:
    [report], [news] = (
        sorter().points("case", [Point(facts=[fact], view="")])[0].sources
        for fact in (SHOPS, COURT)
    )
    assert (report.text_id, report.announcement_id) == (5, None)
    assert (news.text_id, news.announcement_id, news.passage) == (None, 5, 1)


def test_a_case_without_a_fact_is_no_case() -> None:
    with pytest.raises(NothingLeft):
        drafted(case(points=[Point(facts=[], view="It is good.")]), sorter(), PLAN, RULES)


def test_one_good_test_is_enough_and_none_is_a_problem() -> None:
    bad = wrong("closing_price", "day", 20)
    draft = drafted(case(tests=[bad, *case().tests, *case().tests]), sorter(), PLAN, RULES)
    assert (len(draft.tests), draft.problems, draft.left_out) == (1, [], 1)
    many = [wrong("closing_price", "day", -at) for at in range(10, 40)]
    assert len(drafted(case(tests=many), sorter(), PLAN, RULES).tests) == 3
    assert "must be a fall" in drafted(case(tests=[bad]), sorter(), PLAN, RULES).problems[0]
    assert drafted(case(tests=[]), sorter(), PLAN, RULES).problems


@pytest.mark.parametrize(
    ("text", "source", "on", "why"),
    [
        (COURT.text, "B1", "2026-08-03", None),
        ("It hopes for a decision on August 9.", "B2", "2026-08-09", None),
        (COURT.text, "B1", "2026-08-04", "does not name its day, 2026-08-04"),
        # The day is that of something else in the passage, or of another year.
        ("A new shop opens.", "B3", "2026-07-15", "does not name its day"),
        ("The dividend is paid on 14 July 2026.", "B4", "2026-07-14", "No passage"),
        ("The court heard the case on 14 July.", "B4", "2026-07-14", "as one ahead"),
        ("The court will hear it on 14 July.", "B5", "2026-07-14", "names the day 2026-07-14"),
        (COURT.text, "B1", "2027-08-03", "no day after today"),
        ("The court decides soon.", "B1", "", "no day after today"),
        ("The court decides.", "B9", "2026-08-03", "does not stand in a passage"),
    ],
)
def test_the_event_of_a_short_idea(text: str, source: str, on: str, why: str | None) -> None:
    event = Event(text=text, passages=[source], on=on)
    tests = [wrong("closing_price", "day", -20, "2026-08-31")]
    draft = drafted(case(frame="short", event=event, tests=tests), sorter(), PLAN, RULES)
    if why is None:
        assert (str(draft.event_on), draft.problems) == (on, [])
    else:
        assert why in draft.problems[0] and draft.event_on is None


@pytest.mark.parametrize(
    ("said", "findings", "verdict"),
    [
        ("stands", {"1": "holds", "2": "weak"}, "stands"),
        ("stands", {"1": "holds", "2": "fails"}, "doubts"),
        ("stands", {"1": "holds"}, "doubts"),
        ("stands", {"1": "holds", "9": "holds"}, "doubts"),
        ("doubts", {"1": "holds", "2": "holds"}, "doubts"),
        ("rejected", {}, "rejected"),
    ],
)
def test_code_never_lifts_a_verdict(said: Any, findings: dict[str, Any], verdict: str) -> None:
    draft = drafted(case(), sorter(), PLAN, RULES)
    answers = [Answer(id=at, why="So.", finding=one) for at, one in findings.items()]
    ruling = Ruling(answers=answers, to_fix=[], why="It costs 5% too much.", verdict=said)
    items, now = answered(ruling, sorter(), draft)
    assert now == verdict
    assert not [one for one in items if one.part == "verdict"]  # its reason held a number


def test_a_view_falls_with_the_facts_of_its_point() -> None:
    items = drafted(case(), sorter(), PLAN, RULES).items
    gone = Looked(finding="not_supported")
    at = next(at for at, one in enumerate(items) if one.text == SHOPS.text)
    left = [items[one].text for one in views_to_judge(items, {at: gone})]
    assert left == ["Its shops", "A win would help.", "The supplier leaves."]
    more = looked_at(
        Look(added=["rival"], why="A rival.", only_a_view=False, order_or_promise=False)
    )
    fine = Looked(finding="supported")
    looked = all_looked(items, [gone, fine], [more, fine, fine])
    assert looked[0].finding == "adds"
    assert [one.finding for one in looked.values()].count("no_fact") == 1
    with pytest.raises(NothingLeft):
        must_stand(items, looked, "long")
    # One that names what was added, or an order, is no view, whatever else the checker says.
    listed = Look(added=["a rival"], why="", only_a_view=True, order_or_promise=False)
    order = Look(added=[], why="", only_a_view=True, order_or_promise=True)
    assert [looked_at(one).finding for one in (listed, order)] == ["adds", "advice"]
    with pytest.raises(ValueError):
        all_looked(items, [gone], [more, fine, fine])


def test_a_point_with_only_the_price_left_is_a_lost_one() -> None:
    price = Sentence(text="{P1}", passages=[])
    points = [Point(facts=[SHOPS, price], view=""), Point(facts=[COURT], view="")]
    items = sorter().points("case", [*points, Point(facts=[price], view="")])
    assert not lost_points(items, {})  # the third never had a fact to lose
    assert lost_points(items, {0: Looked(finding="not_supported")})


def test_the_rules_come_from_the_settings() -> None:
    wide = replace(RULES, most_fall=70, reach=Decimal(2))
    assert not isinstance(made(wrong("closing_price", "day", -60), KNOWN, "long", TODAY, wide), str)


def test_our_sentence_on_the_price_is_no_fact_for_a_side() -> None:
    price = Point(facts=[Sentence(text="{P1}", passages=[])], view="")
    items = drafted(
        case(points=[Point(facts=[SHOPS], view=""), price]), sorter(), PLAN, RULES
    ).items
    items += sorter().points("against", [Point(facts=[COURT], view="")])
    fine = {at: Looked(finding="supported") for at in range(len(items))}
    must_stand(items, fine, "long")
    assert not lost_points(items, fine)
    shops = next(at for at, one in enumerate(items) if one.text == SHOPS.text)
    lost = fine | {shops: Looked(finding="partly")}
    assert lost_points(items, lost)
    with pytest.raises(NothingLeft):
        must_stand(items, lost, "long")


def test_the_marks_and_the_tables_count_for_the_room() -> None:
    """A report cut into short lines once cost more for its marks than for its words, so that a
    run had no money left for the revision."""
    lines = {f"B{at}": Given(1, at, "text", Place("Its sales rose again.")) for at in range(900)}
    tables = {f"C{at}": Given(1, at, "table", Place("12 34 56 " * 30, True)) for at in range(90)}
    used = [
        NewsUsed(letter=one, announcement_id=1, name="form 6-K", numbers=[], pieces=[[0]])
        for one in "BC"
    ]
    facts = [GivenFact(text="A table.", passages=[name]) for name in tables]
    plan = PLAN.model_copy(update={"news": used, "facts": facts})
    news = [GivenFact(text="A line.", passages=[name]) for name in lines]
    held = Held(lines | tables, {"B": 1})
    shown = given_to_all(plan, news, held, 10_000)
    assert {name[0] for name in shown} == {"B", "C"}  # neither keeps the other out
    without = material_lines(plan, news, [], held.given, names_of(plan))
    whole = material_lines(plan, news, shown, held.given, names_of(plan))
    # A table counts twice, so less than the room is really sent.
    assert 5_000 < sum(map(len, whole)) - sum(map(len, without)) <= 10_000


def test_the_card_says_when_the_years_of_profit_use_an_old_profit() -> None:
    def said(price_day: date, *ends: date, kind: str = "statement") -> str:
        figures = [StoredFigure(measure="profit_per_share", period_end=end) for end in ends]
        sources = [IdeaSource(figure=one) for one in figures]
        return old_profit(IdeaSentence(kind=kind, sources=sources), price_day, 120)

    ended = date(2025, 12, 31)
    assert said(date(2026, 12, 30), ended).startswith("That year ended on 31 December 2025, well")
    assert said(date(2026, 4, 30), ended) == ""  # 120 days: no newer report is due
    assert said(date(2026, 5, 1), ended) != ""
    assert said(date(2026, 12, 30), ended, date(2024, 12, 31)) == ""  # the past, year by year
    assert said(date(2026, 12, 30)) == ""  # the price alone
    assert said(date(2026, 12, 30), ended, kind="fact") == ""
