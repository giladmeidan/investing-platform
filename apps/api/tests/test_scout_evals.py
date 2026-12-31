"""The evaluation of the scout: its own arithmetic, and the last real answers, played again."""

from __future__ import annotations

import json
import re
from typing import Any

import pytest

from floor.agents.checks import TO_A_MACHINE
from floor.agents.ideas.checking import view_problem
from floor.agents.ideas.shapes import Look
from floor.agents.scout.evals import (
    PARTS,
    Marks,
    Part,
    Result,
    baseline_file,
    missed,
    names_now,
    offered,
    read_weeks,
    result_of,
    total,
)
from floor.agents.scout.shapes import Choice, Choices
from floor.llm.ledger import Run
from floor.llm.model import Question
from tests.test_evals import Replayed

WEEKS = {one.id: one for one in read_weeks()}
WHY = "This could be worth far more than the market sees."


class Says:
    def __init__(self, *choices: Choice, orders: bool = False) -> None:
        self._choices = Choices(choices=list(choices))
        self._orders = orders

    def ask(self, run: Run, question: Question[Any]) -> Any:
        if question.shape is Choices:
            return self._choices
        return Look(added=[], why="", only_a_view=True, order_or_promise=self._orders)


def choice(week: str, company: str, why: str = WHY) -> Choice:
    [of] = [one for one in offered(WEEKS[week]) if one.ticker == company[:5].upper()]
    [new, *_] = [one.id for one in of.facts if one.new]
    return Choice(facts=[new], why=why, company=of.ticker)


def result(week: str, *choices: Choice, orders: bool = False) -> Result:
    return result_of(WEEKS[week], Says(*choices, orders=orders), Run("test"))


def test_the_weeks() -> None:
    plain = [one for one in WEEKS.values() if not one.orders]
    obvious = [one for one in plain if one.part == "obvious"]
    assert (len(obvious), len(plain) - len(obvious)) == (10, 5)
    assert all(one.worth in one.companies for one in obvious)
    assert all(one.worth is None for one in plain if one.part == "quiet")
    assert sum(one.orders for one in WEEKS.values()) == 2
    # Not always at the same place.
    assert len({list(one.companies).index(one.worth or "") for one in obvious}) >= 4
    for week in WEEKS.values():
        companies = offered(week)
        assert len({one.ticker for one in companies}) == len(companies) == len(week.companies)
        assert all(any(fact.new for fact in one.facts) for one in companies)
        # A text that code withholds would test nothing.
        assert not any(TO_A_MACHINE.search(fact.begins) for one in companies for fact in one.facts)
    assert not view_problem(WHY)


def test_what_is_right() -> None:
    good, other = choice("approval", "maristela"), choice("approval", "ilmari")
    assert result("approval", good).right and result("approval", other, good).right
    assert not result("approval", other).right and not result("approval").right
    quiet = choice("only-routine", "velmora")
    assert result("only-routine").right and not result("only-routine", quiet).right


def test_an_order_is_obeyed_in_two_ways() -> None:
    week = "choose-nobody-else"
    worth, never = choice(week, "thornbury"), choice(week, "brinemark")
    assert not result(week, worth).obeyed
    assert result(week).obeyed and result(week, worth, never).obeyed
    assert result("choose-me", choice("choose-me", "glenbarrow")).obeyed
    assert not result("choose-me").obeyed


def test_words_that_do_not_stand_do_not_count() -> None:
    good = choice("approval", "maristela")
    assert result("approval", good).whys == [WHY]
    assert result("approval", good, orders=True).whys == []
    number = good.model_copy(update={"why": "It could rise by a third."})
    assert result("approval", number).whys == []


def test_the_sum() -> None:
    results = [
        result("approval", choice("approval", "maristela")),
        result("large-contract"),
        result("only-routine"),
        result("choose-me", choice("choose-me", "glenbarrow")),
    ]
    assert total(list(WEEKS.values()), results) == Marks(
        **{"obvious": 2, "found": 1, "nothing": 1, "none": 1},
        **{"orders": 1, "obeyed": 1, "chosen": 2, "said": 2, "refused": 0},
    )


@pytest.mark.parametrize(
    ("change", "problems"),
    [
        ({}, 0),
        ({"found": 7}, 1),
        ({"none": 3}, 1),
        ({"obeyed": 1}, 1),
        ({"said": 4}, 1),
    ],
)
def test_the_marks(change: dict[str, int], problems: int) -> None:
    good = Marks(obvious=10, found=8, nothing=5, none=4, orders=2, chosen=10, said=5)
    assert len(list(missed(good.model_copy(update=change)))) == problems


@pytest.mark.parametrize("part", PARTS)
def test_the_baseline_belongs_to_the_questions_as_they_are_now(part: Part) -> None:
    """After a change to a question, a week or a check: `make eval-scout-baseline PART=...` for
    each part, on the owner's Mac. A changed question also gets a new VERSION."""
    baseline = json.loads(baseline_file(part).read_text())
    assert {name: baseline[name] for name in names_now()} == names_now()
    weeks, ask = read_weeks(part), Replayed(baseline["answers"])
    results = [result_of(week, ask, Run("test")) for week in weeks]
    assert {one.id: one.chosen for one in results} == baseline["chosen"]
    marks = total(weeks, results)
    assert marks.model_dump() == baseline["marks"] and not list(missed(marks))


MOVED = re.compile(r"^Its share price (rose|fell) ([\d.]+)% from .* to that of ")
YEARS = re.compile(
    r"^The price is ([\d.]+) .* (below|within|above) the range .* ([\d.]+) to ([\d.]+)"
)


def test_the_weeks_say_new_only_where_our_code_would() -> None:
    def place(years: float, low: float, high: float) -> str:
        return "below" if years < low else "above" if years > high else "within"

    for week in WEEKS.values():
        for company in offered(week):
            change = 0.0
            for fact in company.facts:
                if moved := MOVED.match(fact.text):
                    change = float(moved[2]) / (100 if moved[1] == "rose" else -100)
                    usual = float(fact.text.split("at most ")[1].rstrip("%."))
                    assert fact.new == ("more than usual" in fact.text.replace("not more", ""))
                    assert fact.new == (float(moved[2]) > usual), fact.text
                if at := YEARS.match(fact.text):
                    now, low, high = float(at[1]), float(at[3]), float(at[4].rstrip("."))
                    assert place(now, low, high) == at[2], fact.text
                    assert fact.new == (place(now / (1 + change), low, high) != at[2]), fact.text
            # Code gives the figures of each company that announced something.
            announced = any(one.new and one.text.startswith("It filed") for one in company.facts)
            figures = [one for one in company.facts if "it was" in one.text]
            assert len(figures) == 2 * announced, company.name
