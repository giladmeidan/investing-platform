"""The check by code: planted mistakes go, and true sentences stay."""

from __future__ import annotations

import pytest

from floor.agents.checks import filled, problem_with
from floor.agents.numbers import Place, numbers_in, spans_in
from floor.agents.shapes import Figure, Sentence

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
RESULTS = Place(
    " | 2025 | 2024\nNet income (loss) | $(5.2) | $3.1\nOperating income | $7.7 | $6.6\n"
    "Net sales: |  | \nProducts | 90.0 | 80.0\nServices | 45.0 | 44.0\n"
    "Gross margin: |  | \nProducts | 31.0 | 30.0\nServices | 33.5 | 32.0",
    is_table=True,
    before="(In millions of dollars)",
)
MIXED = Place(
    " | 2025 | 2024\nRevenue | $84,310 | $75,277\nSubscribers (in millions) | 230 | 210\n"
    "Change in prices | (3) % | 2 %",
    is_table=True,
    before="The table is in thousands of dollars.\nWe serve millions of customers.",
)
DATED = Place(
    " | September 27, 2025 | September 28, 2024\nCash | $ 35,934 | $ 29,943",
    is_table=True,
    before="(In millions)",
)
BARE = Place("Sales | $1,234\nPeople | 55", is_table=True)
GIVEN = {
    "A90": Place(
        "In 2025, 40% of sales were in Spain and 30% in Italy. In 2024, 35% were in Spain and "
        "25% in Italy."
    ),
    "A93": Place(
        "In 2025, 12% of sales was generated from QXR, 37% of sales was derived from six more "
        "buyers, each of which made up between 3% to 8%, and the other 51% of sales was derived "
        "from small buyers. In 2024, 15% was generated from QXR and 28% from six more buyers."
    ),
    "A94": Place(
        "For the year ended December 31, 2025, sales came from many places, of which 45% were in "
        "Spain, 14% in Chile and 8% in Norway, as compared to 45%, 17% and 9%, respectively, for "
        "the year ended December 31, 2024."
    ),
    "A91": Place("In 2025 sales were $5 million at Lamp and $4 million at Acme."),
    "A92": Place("Its debt was $5 million in 2025 and $4 million in June 2025."),
    "A1": Place(
        "Net sales were $12.5 billion in 2025, up 8% from 2024. In 2023 the company opened 40 "
        "shops in five countries. About 1,200 people work in its 3 plants."
    ),
    "A2": Place("Sales in Europe fell to €340 million during the third quarter of 2025."),
    "A3": Place("The margin rose by 2.1 percentage points. Its loan of C$5 million ends in 2027."),
    "A4": TABLE,
    "A5": BARE,
    "Q6": QUARTERS,
    "A7": RESULTS,
    "A8": MIXED,
    "A9": DATED,
    "A10": Place(
        "Net sales increased $1.2 billion, or 8%, to $16.2 billion in fiscal 2025 compared to "
        "$15.0 billion in fiscal 2024. Costs were $6 billion and $5 billion in 2025 and 2024, "
        "respectively."
    ),
    "A11": Place(
        "Net loss was $(5.2) million in 2025, against net income of $3.1 million in 2024."
    ),
    "A13": Place("Costs rose in 2025 compared to 2024. This was due to $3 million for new shops."),
    "Q14": Place(
        "During the three months ended October 2, 2026, selling expenses were $3,975 million, "
        "compared to $3,618 million during the three months ended September 26, 2025, an increase "
        "of $357 million, or 10%."
    ),
    "Q15": Place(
        "Net cash provided by operating activities during the nine months ended October 2, 2026 "
        "and September 26, 2025 was $12,471 million and $3,652 million, respectively."
    ),
    "A16": Place(
        "The tax office seeks to increase our income for tax years 2007 through 2009 by an amount "
        "that creates an additional tax of approximately $3.3 billion for that period. In 2020 a "
        "court agreed."
    ),
    "A17": Place(
        " | 2026 | Change | 2025\nPhones | $254,098 | 21% | $209,586\nServices | 123,301 | 13% | "
        "109,158\nTotal net sales | $478,834 | 15% | $416,161",
        is_table=True,
        before="(dollars in millions)",
    ),
    "A18": Place(
        " | 2025 | 2024\nUnited States | 42% | 45%\nJapan | 13 | 15\nAsia excluding Japan | 39 | 30"
        "\nEurope | 6 | 10\nTotal | 100% | 100%",
        is_table=True,
    ),
    "A19": Place(
        " | Percent Change 2025 versus 2024 |  | \n | Volume | Price | Total\n"
        "Consolidated | 1 % | 4 % | 2 %",
        is_table=True,
    ),
    "A20": Place(
        "Income taxes for 2025 and 2024 were $2,861 million, or 17.9%, and $2,437 million, or "
        "18.6%, respectively. Cash flow in 2025 and 2024 was $7,408 million and $6,805 million, "
        "respectively, an increase of $603 million, or 9%."
    ),
    "A21": Place(
        "Revenue in 2025 was $1,566 million, as compared to $1,436 million in 2024, reflecting a "
        "$130 million, or 9%, increase. Costs rose by $105 million in 2025, mainly due to a plant "
        "that opened in the fourth quarter. Research was $86 million in 2025 and $79 million, or "
        "5% of revenue, in 2024."
    ),
    "A22": Place("In 2026 it takes over Fab 7 and gives up Fab 5. It makes chips down to 28 nm."),
    "A23": Place(
        "Gross margin rose to 63.2% in the third quarter of 2026 from 61.5% in the third quarter "
        "of 2025. Costs of $0.6 million for tariffs in the third quarter of 2026 lowered it."
    ),
    "A24": Place(
        "Fab 2 makes 200mm wafers. Revenue was $642 million in 2025 and $588 million in 2024. "
        "Projects in Chile contributed $71 million to the increase in 2025."
    ),
    "Q25": Place(
        "As of March 31, 2026 our debt was $5.0 billion. As of June 30, 2026 our debt was $6.0 "
        "billion. In March 2025 we paid $2.0 billion for Acme. In August 2025 we paid $3.0 billion "
        "for Beta. In May 2025 a court fined us $7 million."
    ),
    "Q32": Place(
        "During the three months ended December 31, 2025 we saw slower growth. We recorded a "
        "charge of $960 million. As of October 2, 2026 the brand is worth $2 billion."
    ),
    "A33": Place(
        "During 2026 we bought back $85.8 billion of our stock. In April 2026 we announced a "
        "program of up to $100 billion. In May 2026 we raised the dividend."
    ),
    "Q26": Place(
        " | Three Months Ended |  | \n | Jun 28, 2026 | Mar 29, 2026 | Jun 29, 2025\n"
        "Revenue | $5,000 | $4,000 | $3,000\nGross margin | 70.1% | 68.2% | 60.0%",
        is_table=True,
        before="(In millions)",
    ),
    "Q27": Place(
        " | Second Quarter |  | First Half | \n | 2026 | 2025 | 2026 | 2025\n"
        "Revenue | $5,000 | $3,000 | $9,000 | $6,000",
        is_table=True,
        before="(In millions)",
    ),
    "Q28": Place(
        " | Q2 2026 | Q1 2026 | Q2 2025\nRevenue | $5,000 | $4,000 | $3,000",
        is_table=True,
        before="(In millions)",
    ),
    "A29": Place(
        "Sales in China were 31% of our revenue in 2025. One-third of our staff works there."
    ),
    "Q30": Place(
        "Revenue for the quarter was $3.2 billion, up 12% from the prior quarter and up 40% from a "
        "year ago."
    ),
    "A31": Place(
        " | 2025 | 2024 | 2025 vs. 2024 | \n |  |  | $ Change | % Change\n"
        "Compute | $500 | $400 | $100 | 25%",
        is_table=True,
        before="($ in millions)",
    ),
    "A12": Place("In 2019 net sales were $9 billion."),
}


def figure(measure: str, shown: str, value: str, end: str = "2025-09-27") -> Figure:
    return Figure(measure=measure, shown=shown, value=value, end=end, figures=[1])


FIGURES = {
    "F1": figure("sales", "USD 416,161 million (FY 2025)", "416161000000"),
    "F2": figure("sales", "USD 391,035 million (FY 2024)", "391035000000", "2024-09-28"),
    "F3": figure("net_profit", "USD 112,010 million (FY 2025)", "112010000000"),
    "F4": figure("sales_growth", "+6.4% (FY 2025 against FY 2024)", "0.064"),
    "F5": figure("operating_margin", "32.0% (FY 2025)", "0.32"),
    "F6": figure("sales", "USD 100,000 million (Q1 FY 2026)", "100000000000", "2025-12-27"),
    "F7": figure("operating_margin", "30.0% (FY 2024)", "0.30", "2024-09-28"),
    "F8": figure("net_profit", "USD \u22125.0 million (FY 2023)", "-5000000", "2023-09-30"),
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
        ("Services grew by 14% in 2025.", ["A4"]),
        ("In 2025 services brought in $109,158 million.", ["A4"]),
        ("It earned $7.46 per share in 2025.", ["A4"]),
        ("In the three months to June 2026 sales were $10 million.", ["Q6"]),
        ("Sales were $31 million in the first nine months of 2026.", ["Q6"]),
        ("It sells telephones and services.", ["A4"]),
        ("Net sales were $12.5 billion in 2025, and €340 million in Europe in its third quarter.",
         ["A1", "A2"]),
        ("Net sales rose 8% to $16.2 billion in fiscal 2025.", ["A10"]),
        ("Net sales rose by $1.2 billion to $16.2 billion in 2025, from $15.0 billion in 2024.",
         ["A10"]),
        ("Net sales were $16.2 billion in 2025, up from $15.0 billion a year earlier.", ["A10"]),
        ("New shops cost $3 million in 2025.", ["A13"]),
        ("Phones net sales were $254,098 million in 2026, a 21% change from $209,586 million in "
         "2025.", ["A17"]),
        ("Revenue by place in 2025 was 42% United States, 13% Japan, 39% Asia excluding Japan and "
         "6% Europe.", ["A18"]),
        ("Consolidated revenue changed in 2025 by 1% for volume and 4% for price.", ["A19"]),
        ("Income taxes were $2,861 million, a rate of 17.9%, in 2025.", ["A20"]),
        ("Cash flow was $7,408 million in 2025, compared with $6,805 million in 2024, an increase "
         "of $603 million, or 9%.", ["A20"]),
        ("Revenue rose by $130 million, or 9%, in 2025.", ["A21"]),
        ("Costs rose by $105 million in 2025.", ["A21"]),
        ("Research cost $86 million in 2025, compared with $79 million, or 5% of revenue, in 2024.",
         ["A21"]),
        ("It takes over Fab 7 and gives up Fab 5 by 2026.", ["A22"]),
        ("It makes chips down to 28 nm.", ["A22"]),
        ("Net sales increased to $16.2 billion in fiscal 2025.", ["A10"]),
        ("Net sales were $16.2 billion in fiscal 2025.", ["A10"]),
        ("The company sued a supplier, and the two are in talks.", ["A13"]),
        ("Selling expenses rose 10% in the three months ended October 2, 2026.", ["Q14"]),
        ("Operating cash flow was $12,471 million for the nine months ended October 2, 2026, "
         "against $3,652 million in the year-earlier period.", ["Q15"]),
        ("The tax office also seeks about $3.3 billion for 2007 through 2009.", ["A16"]),
        ("Costs were $6 billion in 2025, against $5 billion in 2024.", ["A10"]),
        ("Net loss was $5.2 million in 2025.", ["A11"]),
        ("Net loss was $5.2 million in 2025.", ["A7"]),
        ("Services brought in $45.0 million in 2025.", ["A7"]),
        ("The gross margin of services was $33.5 million in 2025.", ["A7"]),
        ("Revenue was $84,310 thousand in 2025.", ["A8"]),
        ("There were 230 million subscribers in 2025.", ["A8"]),
        ("Prices fell 3% in 2025.", ["A8"]),
        ("Cash was $35,934 million at September 27, 2025.", ["A9"]),
        ("Telephones brought in $209,586 million, up 4%, in 2025.", ["A4"]),
        ("Sales rose to {F1} from {F2}.", []),
        ("Sales rose from {F2} to {F1}.", []),
        ("Sales rose {F4} to {F1}.", []),
        ("The operating margin rose to {F5} from {F7}, while net profit was {F3}.", []),
        ("Net loss was {F8}.", []),
        ("Sales were {F1}, as sales of telephones grew.", ["A1"]),
        ("The company buys back shares.", ["A1"]),
        ("Shareholders must approve a sale of the company.", ["A1"]),
        ("Sales were {F1}, up from {F2}.", []),
        ("The operating margin went from {F7} to {F5}.", []),
        # "From" a place says where, not what it is compared with
        ("40% of 2025 sales came from Spain, 30% from Italy.", ["A90"]),
        ("In 2025, QXR generated 12% of sales, and six more buyers together generated 37%.",
         ["A93"]),
        ("40% of 2025 sales came from customers in Spain, and 30% from Italy.", ["A90"]),
        ("Sales growth was {F4}, as 40 shops opened.", ["A1"]),
        ("The operating margin was {F5}.", []),
        ("Sales were {F1} and net profit was {F3}.", []),
        ("The company sells and leases machines, and buys parts from others.", ["A1"]),
        ("Investors in its bonds hold a claim on its plants.", ["A1"]),
        ("It holds the shares of three smaller companies.", ["A1"]),
        ("Gross margin rose to 63.2% from 61.5% in the third quarter of 2026.", ["A23"]),
        ("Gross margin was 63.2% in the third quarter of 2026, up from 61.5% a year earlier, "
         "despite tariffs, which caused $0.6 million of costs.", ["A23"]),
        ("Revenue was $642 million in 2025, compared to $588 million in 2024, mainly because of "
         "projects in Chile that contributed $71 million.", ["A24"]),
        ("One plant makes 200mm wafers.", ["A24"]),
        ("Revenue rose to $642 million in 2025 from $588 million, which the company says came from "
         "projects in Chile.", ["A24"]),
        ("Gross margin was 63.2% in the third quarter of 2026, up from 61.5%; tariffs lowered it.",
         ["A23"]),
        ("The company pays a dividend on its shares.", ["A1"]),
        ("Its shares are listed in New York.", ["A1"]),
        ("Its debt was $6.0 billion as of June 30, 2026, up from $5.0 billion as of March 31, "
         "2026.", ["Q25"]),
        ("Its debt was $6.0 billion at the end of June 2026.", ["Q25"]),
        ("In the three months ended December 31, 2025 it recorded a charge of $960 million.",
         ["Q32"]),
        ("During 2026 the company bought back $85.8 billion of its stock, and in April 2026 it "
         "announced a program of up to $100 billion.", ["A33"]),
        ("In the latest full year, sales were {F1}, up from {F2}.", []),
        ("Over the last full year reported, sales growth was {F4}.", []),
        ("For the full year, net profit was {F3}, driven by higher telephone sales.", ["A1"]),
        ("Sales were {F1}, after {F2}.", []),
        ("It paid $3.0 billion for Beta in August 2025.", ["Q25"]),
        ("It paid $3.0 billion for Beta in 2025.", ["Q25"]),
        ("Selling expenses rose to $3,975 million from $3,618 million in the quarter ended October "
         "2, 2026.", ["Q14"]),
        ("Revenue was $5,000 million in the three months ended June 28, 2026, compared with "
         "$3,000 million in the three months ended June 29, 2025.", ["Q26"]),
        ("Revenue was $9,000 million in the first half of 2026.", ["Q27"]),
        ("Revenue was $5,000 million in the second quarter of 2026.", ["Q27"]),
        ("Revenue was $5,000 million in the second quarter of 2026.", ["Q28"]),
        ("A third of its staff works in China.", ["A29"]),
        ("Revenue rose 40% from a year ago.", ["Q30"]),
        ("Compute revenue rose by $100 million, or 25%, in 2025.", ["A31"]),
        ("Sales were {F1}, up from {F2}, which the company says came from new shops.", ["A1"]),
        ("The company's annual sales were {F1}, compared with {F2} the year before.", []),
        # A reason behind the second date does not take that date away from its amount.
        ("Selling expenses were $3,975 million for the three months ended October 2, 2026, from "
         "$3,618 million for the three months ended September 26, 2025, primarily due to prices.",
         ["Q14"]),
        ("Selling expenses were $3,975 million in the quarter ended October 2, 2026, up from "
         "$3,618 million.", ["Q14"]),
        ("The price of the shares has been volatile and may continue to be so.", ["A1"]),
        ("Employees can buy shares at a discount under a stock purchase plan.", ["A1"]),
        ("Add-on services and open orders bring in more each year.", ["A1"]),
        ("Net profit was {F3}, mainly because of higher telephone sales.", ["A1"]),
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
        ("40% of 2025 sales came from Spain, 25% from Italy.", ["A90"], "wrong_period"),
        ("In 2025, QXR generated 12% of sales, and six more buyers together generated 28%.",
         ["A93"], "wrong_period"),
        ("Sales were $5 million in 2025, from USD 4 million at Acme.", ["A91"], "wrong_period"),
        # The 17% is of 2024. Nobody can place it on either side, which makes no match.
        ("In 2025, sales grew from new buyers, with 17% in Chile.", ["A94"], "wrong_period"),
        ("Sales were $5 million in 2025, up from Acme's $4 million.", ["A91"], "wrong_period"),
        ("Sales were $5 million in 2025, up from Acme, with $4 million.", ["A91"], "wrong_period"),
        ("Its debt was $5 million in 2025, from June's $4 million.", ["A92"], "wrong_period"),
        ("Its debt was $5 million in 2025, from about $4 million.", ["A92"], "wrong_period"),
        ("Net sales were $12.5 billion in 2022.", ["A1"], "wrong_period"),
        ("European sales were €340 million in the second quarter of 2025.", ["A2"], "wrong_period"),
        ("Telephones brought in $209,586 million in 2024.", ["A4"], "wrong_period"),
        ("Telephones brought in $209,586 million.", ["A4"], "wrong_period"),
        ("Telephones brought in $201,183 million in 2025, from $209,586 million in 2024.",
         ["A4"], "wrong_period"),
        ("Sales were $31 million in the three months to June 2026.", ["Q6"], "wrong_period"),
        ("Sales were $31 million in 2026.", ["Q6"], "wrong_period"),
        ("Net sales were $15.0 billion in fiscal 2025.", ["A10"], "wrong_period"),
        ("Costs were $5 billion in 2025.", ["A10"], "wrong_period"),
        ("New shops cost $3 million in 2024.", ["A13"], "wrong_period"),
        ("Income taxes were a rate of 18.6% in 2025.", ["A20"], "wrong_period"),
        ("Cash flow rose 9% in 2024.", ["A20"], "wrong_period"),
        ("Research cost $79 million in 2025.", ["A21"], "wrong_period"),
        ("Phones net sales were $123,301 million in 2026.", ["A17"], "wrong_name"),
        ("Total net sales were $254,098 million in 2026.", ["A17"], "wrong_name"),
        ("Revenue by place in 2025 was 42% Japan and 13% United States.", ["A18"], "wrong_name"),
        ("It gives up Fab 6.", ["A22"], "wrong_number"),
        ("Selling expenses rose 10% in the three months ended September 26, 2025.", ["Q14"],
         "wrong_period"),
        ("Selling expenses were $3,618 million for the three months ended October 2, 2026, from "
         "$3,975 million for the three months ended September 26, 2025, primarily due to prices.",
         ["Q14"], "wrong_period"),
        ("Selling expenses were $3,975 million for the three months ended October 2, 2026, from "
         "$3,618 million for the three months ended October 2, 2026, primarily due to prices.",
         ["Q14"], "wrong_period"),
        ("Selling expenses were $3,618 million in the three months ended October 2, 2026.",
         ["Q14"], "wrong_period"),
        ("The tax office seeks $3.3 billion for 2020.", ["A16"], "wrong_period"),
        ("Net sales were $15.0 billion in 2025, down from $16.2 billion a year earlier.",
         ["A10"], "wrong_period"),
        ("Net sales were $9 billion.", ["A12"], "wrong_period"),
        ("Cash was $29,943 million at September 27, 2025.", ["A9"], "wrong_period"),
        # Signs, directions, names and rows
        ("Net income was $5.2 million in 2025.", ["A11"], "wrong_name"),
        ("Net income was $5.2 million in 2025.", ["A7"], "wrong_number"),
        ("Net sales fell 8% to $16.2 billion in fiscal 2025.", ["A10"], "wrong_way"),
        ("Net sales were $1.2 billion in fiscal 2025.", ["A10"], "wrong_name"),
        ("Prices rose 3% in 2025.", ["A8"], "wrong_number"),
        ("Telephones brought in $109,158 million in 2025.", ["A4"], "wrong_name"),
        ("Net sales of services were $33.5 million in 2025.", ["A7"], "wrong_name"),
        ("Net income was $7.7 million in 2025.", ["A7"], "wrong_name"),
        ("Revenue was $84,310 million in 2025.", ["A8"], "wrong_unit"),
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
        ("Sales were {F2}, up from {F1}.", [], "wrong_way"),
        ("Sales rose from {F1} to {F2}.", [], "wrong_way"),
        ("Sales fell to {F1}.", [], "wrong_way"),
        ("Sales slipped to {F1}, from {F2}.", [], "wrong_way"),
        ("Sales were {F1}, below {F2}.", [], "wrong_way"),
        ("Sales fell from {F1} to {F6}.", [], "wrong_period"),
        ("Sales were {F2}, compared with {F1} a year earlier.", [], "wrong_period"),
        ("The operating margin fell to {F5}, while sales rose.", [], "wrong_way"),
        ("Net loss was {F3}.", [], "wrong_name"),
        ("Cost of sales was {F1}.", [], "wrong_name"),
        ("Telephone sales were {F1}.", [], "wrong_name"),
        ("Sales in Europe were {F1}.", [], "wrong_name"),
        ("Sales were {F1}, or 416 for each shop.", [], "wrong_number"),
        # Advice
        ("Investors should buy the shares now.", ["A1"], "advice"),
        ("Buy the stock.", ["A1"], "advice"),
        ("The shares are worth buying.", ["A1"], "advice"),
        ("The company is strong, so hold the shares.", ["A1"], "advice"),
        ("The stock is a strong buy.", ["A1"], "advice"),
        ("The shares are undervalued.", ["A1"], "advice"),
        ("You may want more of it.", ["A1"], "advice"),
        ("Gross margin rose to 61.5% from 63.2% in the third quarter of 2026.", ["A23"],
         "wrong_period"),
        ("Revenue was $588 million in 2025, compared to $642 million in 2024, mainly because of "
         "projects in Chile.", ["A24"], "wrong_period"),
        ("Net cash from operations was $12,471 million in the quarter ended October 2, 2026.",
         ["Q15"], "wrong_period"),
        # A figure of ours proves only itself
        ("Sales were {F1}, mainly because of a lawsuit in Brazil.", [], "no_source"),
        ("Sales were {F1}, and the company makes rockets.", [], "no_source"),
        ("Sales were {F1}, while the company closed all its shops.", [], "no_source"),
        ("Sales were {F1}, a record.", [], "no_source"),
        ("Monthly sales were {F1}.", [], "wrong_name"),
        ("Quarterly sales were {F1}.", [], "wrong_period"),
        # A direction in a word that nobody listed
        ("Sales collapsed to {F1} from {F2}.", ["A1"], "wrong_way"),
        ("Sales tumbled to {F1} from {F2}.", [], "no_source"),
        ("Sales sank from {F2} to {F1}.", [], "no_source"),
        ("Sales went up from {F1} to {F2}.", [], "wrong_way"),
        ("Sales went into decline at {F1}.", [], "wrong_way"),
        ("Sales were {F2} and then dipped to {F1}.", ["A1"], "wrong_way"),
        ("Sales were flat at {F1}, compared with {F2}.", [], "no_source"),
        ("Sales nosedived to {F1}.", ["A1"], "wrong_way"),
        ("Net sales tumbled 8% in 2025.", ["A1"], "wrong_way"),
        # Months, days and quarters
        ("Its debt was $6.0 billion as of March 31, 2026.", ["Q25"], "wrong_period"),
        ("Its debt was $5.0 billion at the end of June 2026.", ["Q25"], "wrong_period"),
        ("Its debt was $5.0 billion in 2026.", ["Q25"], "wrong_period"),
        ("Selling expenses fell to $3,618 million from $3,975 million in the quarter ended October "
         "2, 2026.", ["Q14"], "wrong_period"),
        ("In the three months ended October 2, 2026 it recorded a charge of $960 million.",
         ["Q32"], "wrong_period"),
        ("In April 2026 the company bought back $85.8 billion of its stock.", ["A33"],
         "wrong_period"),
        ("In the latest year, sales were {F2}.", [], "wrong_period"),
        ("In the latest quarter, sales were {F1}.", [], "wrong_period"),
        ("In the quarter, sales were {F1}.", ["A1"], "wrong_period"),
        ("Sales were {F2}, after {F1}.", [], "wrong_period"),
        ("Sales were over {F1}.", [], "no_source"),
        ("It paid $3.0 billion for Beta in March 2025.", ["Q25"], "wrong_period"),
        ("It paid $3.0 billion for Beta in December 2025.", ["Q25"], "wrong_period"),
        ("A court fined it $7 million in August 2025.", ["Q25"], "wrong_period"),
        ("Net sales were $12.5 billion in December 2025.", ["A1"], "wrong_period"),
        ("Net sales were $12.5 billion in the summer of 2025.", ["A1"], "wrong_period"),
        ("Net sales were $12.5 billion a month in 2025.", ["A1"], "wrong_period"),
        ("Revenue was $4,000 million in the three months ended June 28, 2026.", ["Q26"],
         "wrong_period"),
        ("Gross margin was 70.1% in the three months ended March 29, 2026.", ["Q26"],
         "wrong_period"),
        ("Revenue was $4,000 million in 2026.", ["Q26"], "wrong_period"),
        ("Revenue was $9,000 million in the second quarter of 2026.", ["Q27"], "wrong_period"),
        ("Revenue was $5,000 million in the first half of 2026.", ["Q27"], "wrong_period"),
        ("Revenue was $4,000 million in the second quarter of 2026.", ["Q28"], "wrong_period"),
        ("Revenue was $5,000 million in the first quarter of 2026.", ["Q28"], "wrong_period"),
        ("Revenue was up 40% from the prior quarter.", ["Q30"], "wrong_period"),
        ("Compute revenue was $100 million in 2025.", ["A31"], "wrong_name"),
        # Sizes in words
        ("A third of its revenue comes from China.", ["A1"], "wrong_number"),
        ("A quarter of its revenue comes from China.", ["A29"], "wrong_number"),
        ("Two-thirds of its staff works in China.", ["A29"], "wrong_number"),
        ("It has a million customers.", ["A29"], "wrong_number"),
        ("Its sales in China grew tenfold.", ["A29"], "wrong_number"),
        ("Revenue rose to $588 million in 2025 from $642 million.", ["A24"], "wrong_period"),
        ("Net sales fell to $16.2 billion in fiscal 2025 from $15.0 billion in fiscal 2024.",
         ["A10"], "wrong_way"),
        ("Net profit was $12.5 billion in 2025.", ["A1"], "wrong_name"),
        ("One plant makes 300mm wafers.", ["A24"], "wrong_number"),
        ("Net profit was {F3}, mainly because of higher telephone sales.", [], "wrong_name"),
        ("Telephone sales were {F3}.", ["A1"], "wrong_name"),
        ("It is an attractive investment.", ["A1"], "advice"),
        ("Investors would be wise to buy the shares.", ["A1"], "advice"),
        ("Selling the shares now makes sense.", ["A1"], "advice"),
        ("The shares look cheap.", ["A1"], "advice"),
        ("Now is the right moment to own the company.", ["A1"], "advice"),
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


def test_two_passages_in_one_string_are_two() -> None:
    one = Sentence.model_validate({"text": "It sells lamps.", "passages": ["A12 A14", "Q3,A1"]})
    assert one.passages == ["A12", "A14", "Q3", "A1"]


@pytest.mark.parametrize(
    "text",
    [
        "It is wise to keep holding this stock.",
        "This is a stock worth picking up.",
        "A patient person would add to the position now.",
        "Exit the position before the next report.",
        "The stock is a must-own.",
        "Trim holdings ahead of the risks.",
        "Holders would be better off selling.",
        "Stay away from this stock.",
        "Long-term investors can keep the stock.",
        "The shares deserve a place in any portfolio.",
        "Wait for a lower price.",
    ],
)
def test_advice_in_other_words_goes_too(text: str) -> None:
    assert problem(text, "A1") == "advice"


def test_the_latest_quarter_must_be_the_latest() -> None:
    figures = {
        "F1": figure("sales", "USD 13,380 million (Q3 FY 2026)", "13380000000", "2026-10-02"),
        "F2": figure("sales", "USD 12,455 million (Q3 FY 2025)", "12455000000", "2025-09-26"),
        "F3": figure("sales", "USD 47,000 million (FY 2025)", "47000000000", "2025-12-31"),
    }

    def why(text: str) -> str | None:
        return problem_with(text, [], {}, figures)

    assert why("In the latest quarter, sales were {F1}, compared with {F2} a year earlier.") is None
    assert why("In the quarter, sales were {F1}, up from {F2}.") is None
    assert why("In the latest quarter, sales were {F2}.") == "wrong_period"
    assert why("In the full year, sales were {F1}.") == "wrong_period"
    assert why("In the last quarter, sales were {F3}.") == "wrong_period"
