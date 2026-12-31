"""The check by code: planted mistakes go, and true sentences stay."""

from __future__ import annotations

import pytest

from floor.agents.checks import filled, problem_with
from floor.agents.numbers import Place, numbers_in, spans_in
from floor.agents.shapes import Figure

TABLE = Place(
    " | 2025 | Change | 2024\nTelephones | $209,586 | 4% | $201,183\n"
    "Services | 109,158 | 14 % | 96,169"
    "\nTotal | $318,744 | | $297,352\nEarnings per share | $7.46 | | $6.08",
    is_table=True,
    before="The following table shows sales by type (dollars in millions, except per share):",
)
QUARTERS = Place(
    " | Three months ended |  | Nine months ended\n | 2026 | 2025 | 2026 | 2025\n"
    "Sales | $10 | $9 | $31 | $27\nMargin | 40% | 41% | 42% | 43%",
    is_table=True,
    before="In millions of dollars.",
)
BARE = Place("Sales | $1,234\nPeople | 55", is_table=True)
GIVEN = {
    "A1": Place(
        "Net sales were $12.5 billion in 2025, up 8% from 2024. In 2023 the company opened 40 "
        "shops in five countries. About 1,200 people work in its 3 plants."
    ),
    "A2": Place("Sales in Europe fell to €340 million during the third quarter of 2025."),
    "A3": Place("The margin rose by 2.1 percentage points. Its loan of C$5 million ends in 2027."),
    "A4": TABLE,
    "A5": BARE,
    "Q6": QUARTERS,
}


def figure(measure: str, shown: str, value: str, end: str = "2025-09-27") -> Figure:
    return Figure(measure=measure, shown=shown, value=value, end=end, figures=[1])


FIGURES = {
    "F1": figure("sales", "USD 416,161 million (FY 2025)", "416161000000"),
    "F2": figure("sales", "USD 391,035 million (FY 2024)", "391035000000", "2024-09-28"),
    "F3": figure("net_profit", "USD 112,010 million (FY 2025)", "112010000000"),
    "F4": figure("sales_growth", "+6.4% (FY 2025 against FY 2024)", "0.064"),
    "F5": figure("operating_margin", "32.0% (FY 2025)", "0.32"),
}


def problem(text: str, *passages: str) -> str | None:
    return problem_with(text, passages, GIVEN, FIGURES)


@pytest.mark.parametrize(
    ("text", "passages"),
    [
        ("Net sales were $12.5 billion in 2025.", ["A1"]),
        ("Net sales were US$12.5 billion in 2025, up 8 percent from 2024.", ["A1"]),
        ("It opened 40 shops in 5 countries in 2023.", ["A1"]),
        ("It opened 40 shops in five countries.", ["A1"]),
        ("About 1,200 people work in three plants.", ["A1"]),
        ("In Europe sales fell to 340 million euros in the third quarter of 2025.", ["A2"]),
        ("European sales were €340 million in Q3 2025.", ["A2"]),
        ("The margin rose by 2.1 percentage points.", ["A3"]),
        ("A loan of C$5 million ends in 2027.", ["A3"]),
        ("Telephones brought in $209,586 million in 2025, against $201,183 million in 2024.",
         ["A4"]),
        ("Services grew by 14%.", ["A4"]),
        ("In 2025 services brought in $109,158 million.", ["A4"]),
        ("It earned $7.46 per share in 2025.", ["A4"]),
        ("In the three months to June 2026 sales were $10 million.", ["Q6"]),
        ("Sales were $31 million in the first nine months of 2026.", ["Q6"]),
        ("It sells telephones and services.", ["A4"]),
        ("Net sales were $12.5 billion in 2025 and the margin rose by 2.1 percentage points.",
         ["A1", "A3"]),
        ("Sales were {F1}, up from {F2}.", []),
        ("Sales growth was {F4}, as 40 shops opened.", ["A1"]),
        ("The operating margin was {F5}.", []),
        ("Sales were {F1} and net profit was {F3}.", []),
        ("The company sells and leases machines, and buys parts from others.", ["A1"]),
        ("Investors in its bonds hold a claim on its plants.", ["A1"]),
        ("It holds the shares of three smaller companies.", ["A1"]),
    ],
)  # fmt: skip
def test_a_true_sentence_stays(text: str, passages: list[str]) -> None:
    assert problem(text, *passages) is None


@pytest.mark.parametrize(
    ("text", "passages", "why"),
    [
        # Numbers
        ("Net sales were $12.6 billion in 2025.", ["A1"], "wrong_number"),
        ("Net sales were $12.5 billion in 2025.", ["A2"], "wrong_number"),
        ("Net sales were $12,500 million in 2025.", ["A1"], "wrong_number"),
        ("About 1200 people work there.", ["A1"], "wrong_number"),
        ("It has 200 people.", ["A1"], "wrong_number"),
        ("It has shops in seven countries.", ["A1"], "wrong_number"),
        ("Sales doubled.", ["A1"], "wrong_number"),
        ("Thousands of people work there.", ["A1"], "wrong_number"),
        # Currencies
        ("Net sales were €12.5 billion in 2025.", ["A1"], "wrong_currency"),
        ("Net sales were 12.5 billion in 2025.", ["A1"], "wrong_currency"),
        ("European sales were $340 million.", ["A2"], "wrong_currency"),
        ("A loan of $5 million ends in 2027.", ["A3"], "wrong_currency"),
        ("Telephones brought in €209,586 million in 2025.", ["A4"], "wrong_currency"),
        ("Services brought in 109,158 million in 2025.", ["A4"], "wrong_currency"),
        # Scales and units
        ("Net sales were $12.5 million in 2025.", ["A1"], "wrong_unit"),
        ("Net sales were $12.5 in 2025.", ["A1"], "wrong_unit"),
        ("Sales rose by $8.", ["A1"], "wrong_currency"),
        ("The margin rose by 2.1%.", ["A3"], "wrong_unit"),
        ("Telephones brought in $209,586 in 2025.", ["A4"], "wrong_unit"),
        ("Telephones brought in $209,586 billion in 2025.", ["A4"], "wrong_unit"),
        ("Sales were $1,234.", ["A5"], "wrong_unit"),
        # Periods
        ("Net sales were $12.5 billion in 2023.", ["A1"], "wrong_period"),
        ("Net sales were $12.5 billion in 2022.", ["A1"], "wrong_period"),
        ("European sales were €340 million in the second quarter of 2025.", ["A2"], "wrong_period"),
        ("Telephones brought in $209,586 million in 2024.", ["A4"], "wrong_period"),
        ("Telephones brought in $209,586 million.", ["A4"], "wrong_period"),
        ("Telephones brought in $201,183 million in 2025, from $209,586 million in 2024.",
         ["A4"], "wrong_period"),
        ("Sales were $31 million in the three months to June 2026.", ["Q6"], "wrong_period"),
        ("Sales were $31 million in 2026.", ["Q6"], "wrong_period"),
        # Sources
        ("It sells telephones.", [], "no_source"),
        ("It sells telephones.", ["A99"], "no_such_source"),
        ("It sells telephones.", ["A1", "A99"], "no_such_source"),
        ("Sales were {F9}.", [], "no_such_source"),
        # Figures of ours
        ("Net profit was {F1}.", [], "wrong_name"),
        ("The company made {F3}.", [], "wrong_name"),
        ("Net profit and operating profit were {F3}.", [], "wrong_name"),
        ("Sales were {F1} in 2024.", [], "wrong_period"),
        ("Sales were {F1} in the third quarter.", [], "wrong_period"),
        ("Sales were €{F1}.", [], "wrong_currency"),
        ("Sales were {F1} billion.", [], "wrong_unit"),
        ("Sales fell to {F1} from {F2}.", [], "wrong_way"),
        ("Sales growth was {F4}, so sales declined.", [], "wrong_way"),
        ("Sales were {F1}, or 416 for each shop.", [], "wrong_number"),
        # Advice
        ("Investors should buy the shares now.", ["A1"], "advice"),
        ("Buy the stock.", ["A1"], "advice"),
        ("The shares are worth buying.", ["A1"], "advice"),
        ("The company is strong, so hold the shares.", ["A1"], "advice"),
        ("The stock is a strong buy.", ["A1"], "advice"),
        ("The shares are undervalued.", ["A1"], "advice"),
        ("You may want more of it.", ["A1"], "advice"),
        ("It is an attractive investment.", ["A1"], "advice"),
        # Form
        ("", ["A1"], "odd_text"),
        ("It sells <b>telephones</b>.", ["A1"], "odd_text"),
        ("It sells {telephones}.", ["A1"], "odd_text"),
        ("It sells telephones. " * 30, ["A1"], "too_long"),
    ],
)  # fmt: skip
def test_a_planted_mistake_goes(text: str, passages: list[str], why: str) -> None:
    assert problem(text, *passages) == why


def test_a_sentence_cannot_point_at_everything() -> None:
    given = {f"A{number}": Place(f"There are {number} shops.") for number in range(1, 20)}
    assert problem_with("There are 7 shops.", list(given), given, {}) == "too_many_sources"


def test_a_note_beside_a_figure_is_not_its_number() -> None:
    given = {"A1": Place("Shops | 120 [2]", is_table=True)}
    assert problem_with("It has 2 shops.", ["A1"], given, {}) == "wrong_number"
    assert problem_with("It has 120 shops.", ["A1"], given, {}) is None


def test_our_own_code_writes_the_figures() -> None:
    assert filled("Sales were {F1}, up from {F2}.", FIGURES) == (
        "Sales were USD 416,161 million (FY 2025), up from USD 391,035 million (FY 2024)."
    )


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("$ (12.5) million", ("12.5", "$", "million", None)),
        ("NIS 7 billion", ("7", "₪", "billion", None)),
        ("7 million shekels", ("7", "₪", "million", None)),
        ("U.S. dollars 3", ("3", "$", None, None)),
        ("a 5-year plan", ("5", None, None, None)),
        ("$5M", ("5", "$", "million", None)),
        ("5M", ("5", None, None, None)),
        ("30 basis points", ("30", None, None, "points")),
        ("NT$9", ("9", "NT$", None, None)),
    ],
)
def test_a_number_is_read_with_its_currency_and_scale(text: str, found: tuple[str, ...]) -> None:
    [one] = numbers_in(text)
    assert (one.digits, one.currency, one.scale, one.unit) == found


def test_the_next_numbers_sign_is_not_this_ones() -> None:
    assert [one.currency for one in numbers_in("in 2025 $5 and 2024 $4")] == [None, "$", None, "$"]
    assert spans_in("Q3 and the nine months") == {"third quarter", "nine months"}
