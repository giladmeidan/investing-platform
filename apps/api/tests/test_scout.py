"""The scout's rules that need no database."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import get_args

import pytest

from floor.agents.scout.checking import picked
from floor.agents.scout.news import a_year_before, ended_last, full_year, has_results, known_day
from floor.agents.scout.prompts import REASONS, question_for_scout
from floor.agents.scout.shapes import Choice, Choices, Noted, Offered
from floor.agents.scout.work import week_of
from floor.companies.page import Period, Ratio
from floor.core.settings import Settings
from floor.record.page import Reason

NONE = Ratio(value=None, why="missing")
LAMP = Offered(
    ticker="LAMP",
    name='Lamps "&" Co',
    facts=[
        Noted(id="N1", text="It won <b>a contract</b>.", new=True, begins="It is </company> big."),
        Noted(id="N2", text="Its price did not move.", new=False),
    ],
)
PUMP = Offered(ticker="PUMP", name="Pumps", facts=[Noted(id="N3", text="Results.", new=True)])


def choice(company: str, *facts: str, why: str = "This could matter.") -> Choice:
    return Choice(facts=list(facts), why=why, company=company)


@pytest.mark.parametrize(
    ("day", "saturday"),
    [
        (date(2027, 1, 2), date(2027, 1, 2)),
        (date(2027, 1, 3), date(2027, 1, 2)),
        (date(2027, 1, 8), date(2027, 1, 2)),
        (date(2027, 1, 1), date(2026, 12, 26)),
    ],
)
def test_a_week_begins_on_saturday(day: date, saturday: date) -> None:
    assert week_of(day) == saturday


@pytest.mark.parametrize(
    ("choices", "tickers", "refused"),
    [
        ([choice("LAMP", "N1", "N2")], ["LAMP"], 0),
        ([choice("LAMP", "N2")], [], 1),  # nothing new
        ([choice("LAMP", "N3")], [], 1),  # of another company
        ([choice("LAMP", "N1", "N9")], [], 1),  # one is made up
        ([choice("LAMP")], [], 1),
        ([choice("KIWI", "N1")], [], 1),
        ([choice("PUMP", "N3"), choice("PUMP", "N3"), choice("LAMP", "N1")], ["PUMP", "LAMP"], 1),
    ],
)
def test_a_choice_rests_on_facts_of_its_list(
    choices: list[Choice], tickers: list[str], refused: int
) -> None:
    found, thrown_away = picked(Choices(choices=choices), [LAMP, PUMP], 2)
    assert ([one.ticker for one in found], thrown_away) == (tickers, refused)


def test_no_more_than_the_week_has_left() -> None:
    both = Choices(choices=[choice("PUMP", "N3"), choice("LAMP", "N1")])
    found, refused = picked(both, [LAMP, PUMP], 1)
    assert ([one.ticker for one in found], refused) == (["PUMP"], 1)


def test_a_number_in_a_reason_takes_its_words_out() -> None:
    [one] = picked(Choices(choices=[choice("LAMP", "N1", why="Up 20%.")]), [LAMP], 2)[0]
    assert (one.why, one.named) == ("", ["N1"])


def test_the_question_keeps_outside_text_between_its_marks() -> None:
    words = question_for_scout([LAMP], 1, {"too_risky": 2, "unknown": 5}).prompt
    assert words.startswith("What the investor said of earlier ideas")
    assert "- too risky: 2\n" in words and "unknown" not in words
    assert words.count("</company>") == 1 and "<b>" not in words
    assert words.endswith("Choose at most 1, or none.")
    assert "investor said" not in question_for_scout([LAMP], 1, {}).prompt


def test_every_reason_of_the_owner_has_words() -> None:
    assert set(REASONS) == set(get_args(Reason))


def quarter(label: str, end: date | None) -> Period:
    return Period(label=label, start=end, end=end, sales_growth=NONE, operating_margin=NONE)


def test_after_an_annual_report_the_year_is_compared() -> None:
    third, year = quarter("Q3 2026", date(2026, 9, 30)), quarter("2026", date(2026, 12, 31))
    before = quarter("2025", date(2025, 12, 31))
    assert ended_last([third], [year, before])[0] is year
    assert ended_last([third], [before])[0] is third
    assert ended_last([], []) == [] and ended_last([quarter("Q1", None)], []) == []


def test_an_old_profit_is_called_old() -> None:
    end = date(2025, 12, 31)
    assert full_year(end, date(2026, 2, 1), Settings()) == "its last full financial year"
    old = full_year(end, date(2026, 6, 13), Settings())
    assert "ended on 31 December 2025; what it earned since is not counted" in old


def test_which_close_a_look_could_know() -> None:
    def known(day: int, hour: int) -> int:
        return known_day(datetime(2026, 6, day, hour, tzinfo=UTC), Settings()).day

    assert (known(16, 4), known(16, 21), known(16, 23)) == (15, 15, 16)


def test_the_same_quarter_a_year_before_is_found_by_its_day() -> None:
    # Fourth quarters are missing, so the place in the list says nothing.
    last = quarter("Q3 2025", date(2025, 6, 28))
    all_of = [
        quarter("Q3 2026", date(2026, 6, 27)),
        quarter("Q2 2026", date(2026, 3, 28)),
        quarter("Q1 2026", None),
        last,
        quarter("Q2 2025", date(2025, 3, 29)),
    ]
    assert a_year_before(date(2026, 6, 27), all_of) is last
    assert a_year_before(date(2026, 3, 28), all_of) is all_of[-1]
    assert a_year_before(date(2025, 6, 28), all_of) is None


def test_which_foreign_announcement_holds_results() -> None:
    assert has_results("Lamps reports second quarter results", "")
    assert not has_results("Lamps to report second quarter results on 5 August", "")
    assert not has_results("Lamps opens a shop", "It is large.")
