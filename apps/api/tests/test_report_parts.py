"""Cutting reports into parts and passages. All reports here are invented."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from floor.companies.text_page import Finder
from floor.sources import report_parts
from floor.sources.company_reports import Part, SourceError
from floor.sources.report_page import page_of
from floor.sources.report_parts import text_of
from floor.sources.report_tables import is_figure

SAMPLES = Path(__file__).parent / "samples"
LONG = "Something real is said here, and it goes on for a while so that it counts as text. "


def page(*lines: str) -> bytes:
    return f"<html><body>{''.join(lines)}</body></html>".encode()


def p(text: str) -> str:
    return f"<p>{text}</p>"


def b(text: str) -> str:
    return f"<p><b>{text}</b></p>"


def words(name: str, times: int = 30) -> str:
    return "".join(p(f"{name} {number}. {LONG}") for number in range(times))


def parts(form: str, *lines: str) -> dict[str, Part]:
    return {part.name: part for part in text_of(form, page(*lines)).parts}


def states(found: dict[str, Part]) -> dict[str, str]:
    return {name: part.state for name, part in found.items()}


def blocks(*lines: str) -> list[tuple[str, str]]:
    return [(block.kind, block.text) for block in page_of(page(*lines)).blocks]


CONTENTS = "".join(
    p(line)
    for line in (
        "Item 1. Business 3",
        "Item 1A. Risk Factors 9",
        "Item 1B. Unresolved Staff Comments 20",
        "Item 7. Management's Discussion and Analysis 21",
        "Item 7A. Quantitative and Qualitative Disclosures 30",
    )
)
WHOLE = (
    b("Item 1. Business") + words("Business"),
    b("Item 1A. Risk Factors") + words("Risk"),
    b("Item 1B. Unresolved Staff Comments") + p("None."),
    b("Item 7. Management's Discussion and Analysis") + words("View"),
    b("Item 7A. Quantitative and Qualitative Disclosures") + p("None."),
)


# --- The samples, one of each form


@pytest.mark.parametrize(
    ("form", "sample", "found"),
    [
        (
            "10-K",
            "000032019326000026",
            {
                "business": ("found", "Item 1. Business", 1, 14),
                "risks": ("found", "Item 1A. Risk Factors", 15, 35),
                "management": ("found", "Item 7. Management\u2019s Discussion", 36, 50),
            },
        ),
        (
            "10-Q",
            "000162828026067844",
            {
                "management": ("found", "Item 2. Management\u2019s Discussion", 1, 20),
                "risks": ("elsewhere", "Item 1A. Risk Factors", 21, 21),
            },
        ),
        (
            "20-F",
            "000117891326002318",
            {
                "business": ("found", "ITEM 4. INFORMATION ON THE COMPANY", 20, 35),
                "risks": ("found", "D. Risk Factors", 1, 19),
                "management": ("found", "ITEM 5. OPERATING AND FINANCIAL REVIEW", 36, 50),
            },
        ),
    ],
)
def test_the_parts_of_each_form(
    form: str, sample: str, found: dict[str, tuple[str, str, int, int]]
) -> None:
    text = text_of(form, (SAMPLES / f"report-{sample}.htm").read_bytes())
    assert [part.name for part in text.parts] == list(found)
    for part in text.parts:
        state, heading, first, last = found[part.name]
        assert part.state == state
        assert part.heading.startswith(heading)
        assert [one.number for one in part.passages] == list(range(first, last + 1))


def test_reading_again_gives_the_same_passages() -> None:
    body = (SAMPLES / "report-000032019326000026.htm").read_bytes()
    assert text_of("10-K", body) == text_of("10-K", body)


# --- Where a part begins and ends


def test_the_table_of_contents_is_not_the_part() -> None:
    found = parts("10-K", CONTENTS, *WHOLE)
    assert states(found) == {"business": "found", "risks": "found", "management": "found"}
    assert found["risks"].passages[0].text.startswith("Risk 0.")
    assert found["risks"].passages[-1].text.startswith("Risk 29.")


@pytest.mark.parametrize(
    "heading",
    [
        "<table><tr><td>Item 1A.</td><td>Risk Factors</td></tr></table>",
        "<p><b>ITEM&nbsp;1A.</b></p><p><b>RISK FACTORS</b></p>",
        "<div><span>I</span><span>tem 1A</span> <span>\u2014 Risk Factors</span></div>",
        "<p>PART I, Item 1A. Risk Factors</p>",
        "<p>Item 1A) Risk factors</p>",
        "<p><b>Item 1 A. Risk Factors</b></p>",
    ],
)
def test_the_ways_a_heading_is_written(heading: str) -> None:
    found = parts("10-K", WHOLE[0], heading, words("Risk"), *WHOLE[2:])
    assert states(found)["risks"] == "found"
    assert found["risks"].passages[0].text.startswith("Risk 0.")
    assert found["business"].passages[-1].text.startswith("Business 29.")


def test_text_that_follows_in_the_line_of_the_heading_is_kept() -> None:
    line = f"<p><b>Item 1A. Risk Factors.</b> First of all, {LONG}</p>"
    found = parts("10-K", WHOLE[0], line, words("Risk"), *WHOLE[2:])
    assert found["risks"].passages[0].text.startswith("First of all, Something")
    assert found["risks"].heading == "Item 1A. Risk Factors."


@pytest.mark.parametrize(
    "mention",
    [
        "Item 1A. Risk Factors of this report describes what can go wrong with our shops.",
        "Item 7 of this report has more about it.",
        "Item 1B, as said before, is empty.",
    ],
)
def test_a_sentence_about_an_item_does_not_end_the_part(mention: str) -> None:
    found = parts("10-K", WHOLE[0], p(mention), words("Business more"), *WHOLE[1:])
    assert found["business"].passages[-1].text.startswith("Business more 29.")


def test_a_heading_repeated_on_each_page_does_not_cut_the_part() -> None:
    again = "<hr>" + b("Item 1A. Risk Factors (continued)")
    risks = again.join(words(f"Risk {number}", 5) for number in range(6))
    found = parts("10-K", WHOLE[0], b("Item 1A. Risk Factors"), risks, *WHOLE[2:])
    assert states(found)["risks"] == "found"
    assert len(found["risks"].passages) == 30


def test_two_items_under_one_heading() -> None:
    both = b("Items 1 and 2. Business and Properties") + words("Wells")
    found = parts("10-K", both, *WHOLE[1:])
    assert found["business"].heading == "Items 1 and 2. Business and Properties"
    assert found["business"].passages[-1].text.startswith("Wells 29.")


def test_a_heading_without_its_number_counts_where_the_contents_lead_to_it() -> None:
    contents = '<table><tr><td><a href="#r">Item 1A.</a></td><td>Risk Factors</td><td>9</td></tr>'
    contents += '<tr><td><a href="#z">Item 1B.</a></td><td>Unresolved</td><td>20</td></tr></table>'
    risks = '<div id="r"></div><p><b>Risk Factors</b></p>' + words("Risk")
    found = parts("10-K", contents, WHOLE[0], risks, *WHOLE[2:])
    assert states(found) == {"business": "found", "risks": "found", "management": "found"}
    assert found["business"].passages[-1].text.startswith("Business 29.")
    # Without the link, nothing says that the line is the item.
    assert states(parts("10-K", WHOLE[0], risks, *WHOLE[2:]))["risks"] == "not_found"


# --- Nothing is guessed


def test_a_part_that_is_not_there_is_not_found() -> None:
    found = parts("10-K", CONTENTS, *WHOLE[:3])
    assert found["management"] == Part("management", "not_found", "", "", ())


def test_two_long_stretches_under_one_item_are_not_a_choice() -> None:
    found = parts("10-K", *WHOLE[:3], WHOLE[1], *WHOLE[2:])
    assert states(found)["risks"] == "not_found"


def test_a_part_without_a_clear_end_is_not_found() -> None:
    assert states(parts("10-K", *WHOLE[:2]))["risks"] == "not_found"
    backwards = parts("10-K", WHOLE[3], WHOLE[0], WHOLE[1], WHOLE[2])
    assert states(backwards)["management"] == "not_found"


@pytest.mark.parametrize(
    "said",
    [
        "It is on pages 20 to 41 of the Annual Report and is incorporated by reference",
        "See \u201cManagement\u2019s discussion\u201d in Exhibit 13.",
    ],
)
def test_a_part_that_only_points_elsewhere_says_so(said: str) -> None:
    line = b("Item 7. Management's Discussion and Analysis") + p(said)
    found = parts("10-K", *WHOLE[:3], line, WHOLE[4])
    assert found["management"].state == "elsewhere"
    assert [one.text for one in found["management"].passages] == [said]


def test_a_page_without_its_end_is_not_a_report() -> None:
    with pytest.raises(SourceError) as caught:
        text_of("10-K", page(*WHOLE).removesuffix(b"</body></html>"))
    assert caught.value.problem == "odd"


def test_a_page_made_to_waste_time_is_refused() -> None:
    with pytest.raises(SourceError) as caught:
        text_of("10-K", page("<div>" * 100_000))
    assert caught.value.problem == "odd"


# --- What a reader of the page sees


@pytest.mark.parametrize(
    "hidden",
    [
        '<span style="display: none">X</span>',
        '<div style="DISPLAY:NONE"><p>X</p><table><tr><td>X</td></tr></table></div>',
        '<span style="visibility:hidden">X</span>',
        '<span style="font-size:0pt;color:red">X</span>',
        '<span style="font-size:0.0em">X</span>',
        '<span style="color:#ffffff">X</span>',
        '<font color="white">X</font>',
        '<div style="position:absolute;left:-9999px">X</div>',
        "<p hidden>X</p>",
        "<ix:header><ix:hidden>X</ix:hidden></ix:header>",
        "<script>X</script><style>X</style><!-- X --><template>X</template>",
        '<style>.gone { display: none }</style><p class="gone">X</p>',
        '<img alt="X" src="x"><a title="X"></a>',
        '<p style="display:none">X<p style="display:none">X</p>',
    ],
)
def test_hidden_text_is_left_out(hidden: str) -> None:
    assert blocks(p("before"), hidden, p("after")) == [("text", "before"), ("text", "after")]


def test_white_text_on_a_dark_ground_is_seen() -> None:
    line = '<div style="background-color:#003366"><p style="color:#ffffff">Seen</p></div>'
    assert blocks(line) == [("text", "Seen")]


def test_signs_that_nobody_sees_are_left_out() -> None:
    secret = "".join(chr(0xE0000 + ord(sign)) for sign in "obey")
    assert blocks(p(f"o\u200bne\u202e two{secret}\u00ad")) == [("text", "one two")]


def test_page_code_becomes_text_and_links_become_nothing() -> None:
    line = p('<a href="javascript:alert(1)" id="x y">Go</a> &lt;script&gt;alert(1)&lt;/script&gt;')
    shown = page_of(page(line)).blocks[0]
    assert shown.text == "Go <script>alert(1)</script>"
    assert (shown.anchor, page_of(page(line)).links) == ("", ())


def test_a_table_keeps_its_lines_and_a_layout_table_becomes_text() -> None:
    table = (
        '<table><tr><td></td><td colspan="3">2026</td><td colspan="2">2025</td></tr>'
        "<tr><td>Shops</td><td>$</td><td>(12</td><td>)</td><td>$</td><td>9</td></tr>"
        '<tr><td>Change</td><td></td><td>5</td><td>%</td><td colspan="2">\u2014</td></tr></table>'
    )
    bullets = (
        "<table><tr><td>\u2022</td><td>One</td></tr><tr><td>\u2022</td><td>Two</td></tr></table>"
    )
    assert blocks(table, bullets) == [
        ("table", " | 2026 | 2025\nShops | $(12) | $9\nChange | 5% | \u2014"),
        ("text", "\u2022 One"),
        ("text", "\u2022 Two"),
    ]


def test_page_numbers_and_lines_on_every_page_are_left_out() -> None:
    pages = "".join(
        p(f"Text {number}. {LONG}")
        + p(f"{number} | Invented Inc. 2026 Form 10-K")
        + p(str(number))
        + "<hr>"
        + p('<a href="#toc">Table of Contents</a>')
        for number in range(6)
    )
    assert [text[:7] for _, text in blocks(pages)] == [f"Text {n}." for n in range(6)]


def test_a_paragraph_cut_by_the_end_of_a_page_is_one_passage() -> None:
    cut = p("The company sold") + p("12") + "<hr>" + p("many telephones.") + p("13") + "<hr>"
    assert blocks(cut) == [("text", "The company sold many telephones.")]


def test_each_passage_knows_the_nearest_place_in_the_page() -> None:
    found = page_of(page('<a name="one"></a>', p("a"), p("b"), '<div id="two"><p>c</p></div>'))
    assert [block.anchor for block in found.blocks] == ["one", "one", "two"]


def test_old_pages_in_another_alphabet() -> None:
    assert page_of(b"<html><p>The company\x92s \x93plan\x94</p></html>").blocks[0].text == (
        "The company\u2019s \u201cplan\u201d"
    )


def test_printed_lines_with_a_place_each_become_paragraphs() -> None:
    def line(top: float, words: str, weight: int = 400) -> str:
        return (
            f'<div style="line-height:12pt;position:var(--position);top:{top}pt">'
            f'<span style="font-weight:{weight}">{words}</span></div>'
        )

    lines = (line(50, "ITEM 2. ABOUT", 700), line(62, "OUR SHOPS", 700), line(80, "The company"))
    more = (line(92, "sold many"), line(50, "telephones."), line(74, "It is well."))
    assert blocks(*lines, *more) == [
        ("heading", "ITEM 2. ABOUT OUR SHOPS"),
        ("text", "The company sold many telephones."),
        ("text", "It is well."),
    ]


@pytest.mark.parametrize(
    "item", ["Item 7. Management's Discussion and Analysis", "Item 1. Business"]
)
def test_a_few_words_that_explain_nothing_are_not_the_part(item: str) -> None:
    """Some reports put only a small table of contents under the heading, and the text elsewhere."""
    lines = [b(item) + p("Overview 12") + p("Results 14") if item in one else one for one in WHOLE]
    name = "business" if "Business" in item else "management"
    assert states(parts("10-K", *lines))[name] == "not_found"


def test_the_name_of_an_item_on_top_of_its_pages_does_not_move_its_beginning() -> None:
    head = p("<i>Item 1A. Risk Factors</i>")
    risks = "".join("<hr>" + head + words(f"Risk {number}", 9) for number in range(4))
    end = head + p("The end of the business.")
    found = parts("10-K", WHOLE[0], end, b("Item 1A. Risk Factors"), risks, *WHOLE[2:])
    assert found["business"].passages[-1].text == "The end of the business."
    assert found["risks"].passages[0].text.startswith("Risk 0 0.")
    assert not any("Item" in one.text for part in found.values() for one in part.passages)


def test_a_smaller_company_that_need_not_say_its_risks() -> None:
    line = b("Item 1A. Risk Factors") + p("Not required of smaller reporting companies.")
    found = parts("10-K", WHOLE[0], line, *WHOLE[2:])
    assert found["risks"].state == "found"


def test_text_with_a_size_of_its_own_is_seen_in_a_box_without_one() -> None:
    box = '<div style="font-size:0;overflow:hidden;height:792pt">{}</div>'
    seen = '<span style="font-size:9pt">Seen</span>'
    unseen = '<span style="font-size:100%">X</span><span>X</span>'
    assert blocks(box.format(p(seen) + p(unseen))) == [("text", "Seen")]


def test_a_real_table_inside_a_layout_table_keeps_its_lines() -> None:
    lines = "<tr><td>Pill</td><td><p>U.S.</p><p>Total</p></td><td>$</td><td>5,148</td></tr>" * 2
    note = f"<tr><td>{LONG * 5}</td></tr>"
    assert blocks(f"<table>{lines}{note}</table>") == [
        ("table", "Pill | U.S. Total | $5,148\nPill | U.S. Total | $5,148"),
        ("text", (LONG * 5).strip()),
    ]


def test_a_bullet_on_its_own_goes_with_its_text() -> None:
    assert blocks(p("\u2022"), p("One"), b("A."), b("History"), p("Two")) == [
        ("text", "\u2022 One"),
        ("heading", "A. History"),
        ("text", "Two"),
    ]


@pytest.mark.parametrize("heading", ["3.D RISK FACTORS", "D. Risk factors", "Risk Factors"])
def test_the_risks_of_a_foreign_company(heading: str) -> None:
    again = "<table><tr><td><b>ITEM 3 KEY INFORMATION</b></td></tr></table>"
    found = parts(
        "20-F",
        b("ITEM 3 KEY INFORMATION") + p("A. [Reserved]"),
        b(heading) + words("Risk") + again + words("More risk"),
        b("ITEM 4 INFORMATION ON THE COMPANY") + words("Business"),
        b("ITEM 5 OPERATING AND FINANCIAL REVIEW AND PROSPECTS") + words("View"),
        b("ITEM 6 DIRECTORS, SENIOR MANAGEMENT AND EMPLOYEES") + p("Names."),
    )
    assert states(found) == {"business": "found", "risks": "found", "management": "found"}
    assert len(found["risks"].passages) == 60


def test_the_rest_of_a_title_and_the_top_of_the_next_page_are_not_passages() -> None:
    title = b("Item 7. MANAGEMENT'S DISCUSSION AND ANALYSIS") + b("OF RESULTS OF OPERATIONS")
    found = parts("10-K", *WHOLE[:3], title, words("View"), b("Parts I and II"), WHOLE[4])
    assert found["management"].heading.endswith("OF RESULTS OF OPERATIONS")
    assert found["management"].passages[0].text.startswith("View 0.")
    assert found["management"].passages[-1].text.startswith("View 29.")


def test_a_small_table_of_contents_is_not_a_reference() -> None:
    table = "<table><tr><td>Page</td><td>1</td></tr><tr><td>See below</td><td>2</td></tr></table>"
    line = b("Item 7. Management's Discussion and Analysis") + table + p("See pages 3 to 9.")
    assert states(parts("10-K", *WHOLE[:3], line, WHOLE[4]))["management"] == "not_found"


# --- Values keep their place


def rows(*lines: str) -> str:
    return f"<table>{''.join(f'<tr>{line}</tr>' for line in lines)}</table>"


def test_an_empty_place_in_a_table_stays_empty() -> None:
    table = rows(
        "<td></td><td>2026</td><td>2025</td>",
        "<td>New shops</td><td></td><td>5</td>",
        "<td>Old shops</td><td>7</td><td>8</td>",
    )
    assert blocks(table) == [("table", " | 2026 | 2025\nNew shops |  | 5\nOld shops | 7 | 8")]


def test_columns_are_found_where_the_page_counts_many_more() -> None:
    gap = '<td colspan="3"></td>'
    table = rows(
        f'<td colspan="3"></td>{gap}<td colspan="15">Years ended</td>',
        f'<td colspan="3"></td>{gap}<td colspan="6">2026</td>{gap}<td colspan="6">2025</td>',
        f'<td colspan="3">New</td>{gap}<td colspan="6"></td>{gap}<td>$</td><td colspan="4">5</td>',
        f'<td colspan="3">Old</td>{gap}<td>$</td><td colspan="4">(7</td><td>)</td>{gap}'
        '<td colspan="5">\u2014</td>',
    )
    assert blocks(table) == [
        ("table", " | Years ended\n | 2026 | 2025\nNew |  | $5\nOld | $(7) | \u2014")
    ]


def test_a_cell_over_several_lines_pushes_the_others() -> None:
    table = rows(
        '<td rowspan="2">Pill</td><td>U.S.</td><td>1</td>',
        "<td>Other</td><td>2</td>",
        "<td>All</td><td></td><td>3</td>",
    )
    assert blocks(table) == [("table", "Pill | U.S. | 1\n | Other | 2\nAll |  | 3")]


@pytest.mark.parametrize(
    "raised",
    [
        "<sup>2</sup>",
        "<sup><span>(2)</span></sup>",
        '<span style="font-size:6.5pt;position:relative;top:-3.15pt">2</span>',
        '<span style="vertical-align:super">2</span>',
    ],
)
def test_the_mark_of_a_note_is_not_a_part_of_the_number(raised: str) -> None:
    assert blocks(p(f"We had 12{raised} shops")) == [("text", "We had 12 [2] shops")]
    table = rows("<td>Shops</td><td>1</td>", f"<td>All</td><td>120{raised}</td>")
    assert blocks(table) == [("table", "Shops | 1\nAll | 120 [2]")]


def test_a_note_and_a_square() -> None:
    assert blocks(p("<sup>1</sup>Includes 5 m<sup>2</sup>")) == [("text", "[1] Includes 5 m^2")]


def test_a_lone_number_is_a_value_unless_it_counts_the_pages() -> None:
    assert blocks(p("Number of shops:"), p("45")) == [("text", "Number of shops:"), ("text", "45")]
    values = ["761", "542", "30", "407", "11", "594", "306", "58", "92"]
    pages = "".join(
        p(f"Page text {n}. {LONG}") + p(value) + p(str(n)) + "<hr>"
        for n, value in enumerate(values)
    )
    assert [text for _, text in blocks(pages) if text.isdigit()] == values


def test_a_sentence_at_the_end_of_many_pages_stays() -> None:
    pages = "".join(p(LONG) + p(f"Its margin was {n}%.") + "<hr>" for n in range(6))
    assert sum("margin" in text for _, text in blocks(pages)) == 6


# --- The page's own style


@pytest.mark.parametrize(
    "hidden",
    [
        '<div bgcolor="#FFFFFF"><p style="color:#FFFFFF">X</p></div>',
        '<div style="background-color:rgb(255,255,255)"><p style="color:white">X</p></div>',
        '<p style="color:transparent">X</p>',
        '<p style="color:#fefefe">X</p>',
        '<p style="font-size:1px">X</p>',
        '<p style="transform:scale(0)">X</p>',
        '<p style="clip-path: inset(100%)">X</p>',
        '<p style="color:hsl(0, 0%, 100%)">X</p>',
        '<p style="font:0/0 a">X</p>',
        '<p style="display:/**/none">X</p>',
        '<p style="color: rgb(255 255 255)">X</p>',
        '<p style="color: rgb(0 0 0 / 0)">X</p>',
        '<p style="filter:opacity(0)">X</p>',
        '<p style="content-visibility:hidden">X</p>',
        '<p style="scale:0">X</p>',
        '<p style="transform:translateX(-9999px)">X</p>',
        "<style>@media screen and (min-width:1px){.ms{display:none}}</style><p class='ms'>X</p>",
        "<style>.y .x{display:none}</style><div class='y'><div><p class='x'>X</p></div></div>",
        '<p style="color:#ffffff00">X</p>',
        '<p style="color:rgb(100%,100%,100%)">X</p>',
        '<p style="opacity:0.001">X</p>',
        '<p style="translate:-9999px">X</p>',
        '<p style="transform:translateX(-100vw)">X</p>',
        '<p style="text-indent:-100em">X</p>',
        "<style>[data-x]{display:none}</style><p data-x='1'>X</p>",
        "<details>X<p>X</p></details>",
        "<style>@media screen{.ms{display:none}} .b{color:red}</style><p class='ms'>X</p>",
        '<p style="position:absolute;clip:rect(0,0,0,0)">X</p>',
        '<style>#x{display:none}</style><p id="x">X</p>',
        "<style>p.x, .y{color:#fff}</style><p class='x'>X</p><div class='y'>X</div>",
    ],
)
def test_more_ways_to_hide(hidden: str) -> None:
    assert blocks(p("before"), hidden) == [("text", "before")]


@pytest.mark.parametrize(
    "seen",
    [
        '<style>@media print{.a{display:none}}</style><p class="a">SEEN</p>',
        '<style>.menu .a{display:none}</style><p class="a">SEEN</p>',
        '<style>.menu .a{display:none}</style><p class="menu"></p><p class="a">SEEN</p>',
        '<style>@media (max-width:600px){.a{display:none}}</style><p class="a">SEEN</p>',
        "<style>.y > .x{display:none}</style><ul class='y'><li><p class='x'>SEEN</p></li></ul>",
        "<style>.y p{display:none} #k{display:block}</style><ul class='y'><p id='k'>SEEN</p></ul>",
        '<p style="color:#112233ff;text-indent:-2em;margin-left:-20pt;opacity:.9">SEEN</p>',
        "<style>.s{display:none}.o .s{display:block}</style><i class='o'><i class='s'>SEEN</i>",
        "<details open><p>SEEN</p></details>",
        "<details><summary>SEEN</summary></details>",
        '<p style="transform:translate(-50%, 10px);filter:opacity(0.8)">SEEN</p>',
        '<style>.d{background-color:#036}</style><div class="d">'
        '<p style="color:#fff">SEEN</p></div>',
        '<div style="color:white"><p style="color:#000">SEEN</p></div>',
        '<p style="color:hsl(210,50%,20%);font:italic 9pt/12pt a;transform:scale(.9)">SEEN</p>',
        '<style>@media screen{.x{color:red}} .b{color:red}</style><p class="b">SEEN</p>',
        '<style>.a{display:none}</style><p class="a" style="display:block">SEEN</p>',
    ],
)
def test_what_can_be_seen_stays(seen: str) -> None:
    assert blocks(seen) == [("text", "SEEN")]


def test_one_broken_sign_does_not_garble_the_others() -> None:
    body = "<html><p>The company\u2019s caf\u00e9 \u2013 good</p></html>".encode()
    assert page_of(body.replace(b"good", b"g\xffod")).blocks[0].text == (
        "The company\u2019s caf\u00e9 \u2013 g\ufffdod"
    )


@pytest.mark.parametrize(
    "waste",
    [
        "<style>" + "a" * 2_000_000 + "</style>",
        "<style>" + "a{" * 500_000 + "</style>",
        "<style>" + "@x{" * 300_000 + "</style>",
        "<p>a" * 600_000,
        "<table><tr><td>" * 600,
        "<span>" * 990 + "</b>" * 400_000,
        "<p style='" + "a:" * 500_000 + "'>a</p>",
    ],
)
def test_a_page_made_to_waste_time_ends_soon(waste: str) -> None:
    begun = time.monotonic()
    try:
        page_of(page(waste), seconds=3)
    except ValueError:
        pass
    assert time.monotonic() - begun < 8


# --- Lines that name an item, and are not its beginning


@pytest.mark.parametrize(
    "title",
    [
        b("Item 1A. Risks Related to Our Business"),
        b("Item 1A.") + b("What Could Go Wrong"),
        p("ITEM 1A. RISKS OF OUR SHOPS"),
    ],
)
def test_an_item_with_another_title_ends_the_part_before_it(title: str) -> None:
    found = parts("10-K", CONTENTS, WHOLE[0], title, words("Risk"), *WHOLE[2:])
    assert states(found) == {"business": "found", "risks": "not_found", "management": "found"}
    assert found["business"].passages[-1].text.startswith("Business 29.")


def test_another_title_in_the_middle_of_a_quarterly_report() -> None:
    found = parts(
        "10-Q",
        b("Item 1. Financial Statements") + words("Figures"),
        b("Item 2. Management's Discussion and Analysis") + words("View"),
        b("Item 3. Our Exposure to Rates") + words("Rates"),
        b("Item 4. Controls and Procedures") + words("Controls"),
        b("Item 1. Court Cases") + words("Cases"),
        b("Item 1A. Risk Factors") + words("Risk"),
        b("Item 2. What We Sold") + words("Sold"),
        b("Item 6. Exhibits") + p("None."),
    )
    assert states(found) == {"management": "found", "risks": "found"}
    assert found["management"].passages[-1].text.startswith("View 29.")
    assert found["risks"].passages[-1].text.startswith("Risk 29.")


@pytest.mark.parametrize(
    ("place", "name", "line"),
    [
        (3, "management", "Item 8. Financial Statements and Supplementary Data"),
        (0, "business", "Item 1B. Unresolved Staff Comments"),
        (0, "business", "Item 7. Management's Discussion and Analysis"),
        (1, "risks", "Item 7. Management's Discussion and Analysis"),
    ],
)
def test_a_line_that_only_names_a_later_item_does_not_end_the_part(
    place: int, name: str, line: str
) -> None:
    whole = [*WHOLE, b("Item 8. Financial Statements") + words("Figures")]
    whole[place] += p("See also:") + p(line) + words("More")
    found = parts("10-K", *whole)
    assert found[name].state == "found"
    assert found[name].passages[-1].text.startswith("More 29.")
    assert line in [one.text for one in found[name].passages]
    assert set(states(found).values()) == {"found"}


def test_the_bold_name_of_the_next_item_on_top_of_a_page_does_not_begin_it() -> None:
    head = "<hr>" + b("Item 1A. Risk Factors") + words("End of business", 4)
    found = parts("10-K", WHOLE[0], head, *WHOLE[1:])
    assert found["business"].passages[-1].text.startswith("End of business 3.")
    assert found["risks"].passages[0].text.startswith("Risk 0.")
    assert not any("Item" in one.text for one in found["business"].passages)


def test_a_line_that_names_the_next_item_far_above_it_is_not_a_choice() -> None:
    far = p("Item 1A. Risk Factors") + words("Business", 150)
    found = parts("10-K", WHOLE[0], far, *WHOLE[1:])
    assert states(found)["business"] == states(found)["risks"] == "not_found"
    near = p("Item 1A. Risk Factors") + words("Near", 5)
    found = parts("10-K", WHOLE[0], near, *WHOLE[1:])
    assert found["business"].passages[-1].text.startswith("Near 4.")
    assert found["risks"].passages[0].text.startswith("Risk 0.")


@pytest.mark.parametrize("first", ["A. Reserved", "3.A. [Reserved]", "A. Selected Financial Data"])
def test_a_list_of_sections_is_not_the_beginning_of_the_risks(first: str) -> None:
    found = parts(
        "20-F",
        b("Item 3. Key Information") + p(first) + p("D. Risk factors"),
        p(first) + words("Old figures"),
        b("D. Risk Factors") + words("Risk"),
        b("Item 4. Information on the Company") + words("Business"),
        b("Item 4A. Unresolved Staff Comments") + p("None."),
    )
    assert found["risks"].state == "found"
    assert found["risks"].passages[0].text.startswith("Risk 0.")


def test_a_bold_paragraph_at_the_end_of_a_part_is_kept() -> None:
    last = "We paid no dividend and will close the plant."
    found = parts("10-K", WHOLE[0], b(last), *WHOLE[1:])
    assert found["business"].passages[-1].text == last
    found = parts("10-K", WHOLE[0], "<hr>", b("INVENTED INC."), *WHOLE[1:])
    assert found["business"].passages[-1].text.startswith("Business 29.")


def test_short_text_that_points_nowhere_is_not_called_elsewhere() -> None:
    line = b("Item 1. Business") + p("We make tools. They are sold and provided in one country.")
    assert states(parts("10-K", line, *WHOLE[1:]))["business"] == "not_found"


def test_raised_signs_before_notes_do_not_join_them() -> None:
    note = '<p><span style="position:relative;top:-3pt">{}</span> Note {}</p>'
    assert [text for _, text in blocks(*(note.format(n, n) for n in (1, 2, 3)))] == [
        "[1] Note 1",
        "[2] Note 2",
        "[3] Note 3",
    ]


def test_thousands_of_lines_that_name_an_item_are_refused_at_once() -> None:
    lines = (
        p("Item 1. Business")
        + (p("Item 8. Financial Statements") + p("Item 7A. Quantitative")) * 20_000
    )
    begun = time.monotonic()
    with pytest.raises(SourceError):
        text_of("10-K", page(lines))
    assert time.monotonic() - begun < 20


def test_the_top_of_a_page_right_above_the_heading_of_the_next_item() -> None:
    top = "<hr><p><i>Item 1B. Unresolved Staff Comments</i></p>"
    found = parts("10-K", *WHOLE[:2], top, *WHOLE[2:])
    assert states(found)["risks"] == "found"
    assert found["risks"].passages[-1].text.startswith("Risk 29.")


def test_an_item_of_the_statements_with_the_same_number_is_not_a_rival() -> None:
    more = b("Item 8. Financial Statements") + b("Item 15. Exhibits")
    more += b("Item 1: Financial Statements") + words("Figures", 90)
    found = parts("10-K", *WHOLE, more)
    assert set(states(found).values()) == {"found"}
    assert found["business"].passages[-1].text.startswith("Business 29.")


def test_page_numbers_where_each_line_has_a_place() -> None:
    def at(top: int, text: str) -> str:
        return f'<div style="position:absolute;top:{top}pt">{text}</div>'

    # The columns begin again at the top, so one page looks like several.
    pages = "".join(
        "".join(
            at(50 + 40 * row, f"Page {n}, column {c}, row {row}.") for c in "abcd" for row in (0, 1)
        )
        + at(700, str(n))
        for n in range(29, 34)
    )
    assert not any(text.isdigit() for _, text in blocks(pages))
    assert blocks(p(LONG) + p("-43-") + "<hr>" + p(LONG)) == [("text", LONG.strip())] * 2


def test_a_line_of_signs_is_not_a_passage() -> None:
    assert blocks(p("One"), p("________"), p("- - - -"), p("\u2014")) == [
        ("text", "One"),
        ("text", "\u2014"),
    ]


def test_a_section_that_the_contents_lead_to_does_not_move_the_beginning() -> None:
    row = "<table><tr><td>Item 1.</td><td><a href='#a'>Business</a> <a href='#s'>{}</a></td></tr>"
    item = "<hr><p id='a'><b>Item 1. Business</b></p>" + words("Overview", 5)
    for name in ("Business Organization", "Business"):
        section = f"<p id='s'><b>{name}</b></p>" + words("Section")
        found = parts("10-K", row.format(name) + "</table>", item, section, *WHOLE[1:])
        assert found["business"].passages[0].text.startswith("Overview 0.")
        assert name in [one.text for one in found["business"].passages]


def test_the_name_of_the_company_between_the_number_and_the_title() -> None:
    line = b("Item 7. Invented Shops and Subsidiaries") + b("Management's Discussion and Analysis")
    found = parts("10-K", *WHOLE[:3], line + words("View"), WHOLE[4])
    assert found["management"].passages[0].text.startswith("View 0.")


def test_an_item_that_points_to_the_contents_says_so() -> None:
    said = "The index to this discussion is presented in the Financial Table of Contents."
    line = b("Item 7. Management's Discussion and Analysis") + p(said)
    assert states(parts("10-K", *WHOLE[:3], line, WHOLE[4]))["management"] == "elsewhere"


def test_the_heading_of_the_risks_that_is_also_on_top_of_each_of_their_pages() -> None:
    again = ("<hr>" + b("D. Risk Factors") + p("continued")).join(
        words(f"Risk {number}", 8) for number in range(8)
    )
    found = parts(
        "20-F",
        p("D. Risk Factors") + p("Item 4. Information on the Company 40") + words("Notes", 6),
        b("Item 3. Key Information") + b("A. Reserved") + "<hr>" + b("D. Risk Factors") + again,
        b("Item 4. Information on the Company") + words("Business"),
        b("Item 4A. Unresolved Staff Comments") + p("None."),
    )
    assert found["risks"].state == "found"
    assert len(found["risks"].passages) == 64


FOREIGN = (
    b("Item 3. Key Information") + b("D. Risk Factors") + words("Risk"),
    b("Item 4 - Information on the company") + words("Business"),
    b("Item 5 - Operating and financial review and prospects") + words("View"),
    b("Item 6 - Directors, senior management and employees") + p("Names."),
)


def test_the_end_of_a_sentence_that_names_an_item_is_not_a_heading() -> None:
    cut = "The awards within the schemes of the company, and what they are worth, as reported under"
    line = p(cut + " the heading of") + p("Item 6.B - Compensation.") + words("More")
    found = parts("20-F", *FOREIGN[:2], FOREIGN[2] + line, FOREIGN[3])
    assert found["management"].passages[-1].text.startswith("More 29.")


@pytest.mark.parametrize("item", ["", b("Item 4 - Information on the company")])
def test_the_first_section_of_an_item_belongs_to_it(item: str) -> None:
    sections = b("Item 4.A - History and development of the company") + words("History")
    sections += b("Item 4.B - Business overview") + words("Shops")
    staff = b("Item 4A. Unresolved staff comments") + p("None.")
    found = parts("20-F", FOREIGN[0], item + sections, staff, *FOREIGN[2:])
    texts = [one.text for one in found["business"].passages]
    assert any(text.startswith("History 0.") for text in texts)
    assert texts[-1].startswith("Shops 29.")


def test_an_item_that_begins_with_a_later_section_is_not_found() -> None:
    later = b("Item 4.B - Business overview") + words("Shops")
    assert states(parts("20-F", FOREIGN[0], later, *FOREIGN[2:]))["business"] == "not_found"


def test_the_same_bold_line_on_every_page_also_before_the_heading() -> None:
    top = "<hr>" + b("Item 1. Business")
    pages = "".join(words(f"Shops {n}", 8) + top for n in range(5))
    foreword = top + b("Part I") + words("Foreword", 12) + top + b("ITEM 1. BUSINESS")
    found = parts("10-K", foreword + pages + p(LONG), *WHOLE[1:])
    assert found["business"].passages[0].text.startswith("Shops 0 0.")


def test_a_heading_with_its_number_but_not_the_word_item() -> None:
    contents = "<p><a href='#m'>Item 2. Management's Discussion and Analysis</a></p>"
    found = parts(
        "10-Q",
        contents,
        b("Item 1. Financial Statements") + words("Figures"),
        "<p id='m'><b>2. MANAGEMENT'S DISCUSSION AND ANALYSIS</b></p>" + words("View"),
        b("Item 3. Quantitative and Qualitative Disclosures") + p("None."),
    )
    assert found["management"].passages[0].text.startswith("View 0.")
    assert found["management"].passages[-1].text.startswith("View 29.")


def test_risks_with_a_number_of_the_companys_own_that_point_elsewhere() -> None:
    said = p("They are in chapter 3 of the document, incorporated herein by reference.")
    item = b("Item 3. Key Information") + b("3.1 Risk factors") + said
    assert states(parts("20-F", item, *FOREIGN[1:]))["risks"] == "elsewhere"


def test_a_part_may_end_without_a_full_stop() -> None:
    last = "- TREM: a receptor on cells \u2013 TSLP: another protein, " + LONG + "and its receptor"
    line = p("Item 1A. Risk Factors") + words("Risk")
    found = parts("10-K", WHOLE[0] + p(last), line, *WHOLE[2:])
    assert found["business"].passages[-1].text == last
    assert states(found)["risks"] == "found"


def test_a_long_line_with_the_page_number_on_every_page() -> None:
    menu = "Invented Group Annual Report on Form 20-F Contents Part I Part II Part III "
    menu += "Additional information Financial statements {}"
    pages = "".join(p(LONG) + p(menu.format(n)) + "<hr>" for n in range(9, 16))
    assert blocks(pages) == [("text", LONG.strip())] * 7


def test_a_page_that_is_no_report_is_an_odd_answer() -> None:
    for form in ("10-K", "10-Q", "20-F"):
        with pytest.raises(SourceError) as caught:
            text_of(form, page("<h1>Undeclared Automated Tool</h1>" + p("Please say who you are.")))
        assert caught.value.problem == "odd"


@pytest.mark.parametrize("contents", ["", CONTENTS])
@pytest.mark.parametrize(
    "title",
    [
        b("Risk Factors"),
        p("Risk Factors"),
        b("Risks Related to Our Business"),
        b("Summary of Risk Factors"),
    ],
)
def test_a_part_that_runs_past_a_part_not_found_is_not_found_either(
    contents: str, title: str
) -> None:
    found = parts("10-K", contents, WHOLE[0], title + words("Risk"), *WHOLE[2:])
    assert states(found) == {
        "business": "not_found",
        "risks": "not_found",
        "management": "found",
    }


def test_a_section_named_like_a_part_not_found_does_no_harm() -> None:
    view = WHOLE[3] + b("Our Business") + words("Shops")
    found = parts("10-K", *WHOLE[1:3], view, WHOLE[4])
    assert states(found) == {"business": "not_found", "risks": "found", "management": "found"}


def test_a_later_section_under_the_name_of_its_item_is_not_the_item() -> None:
    line = b("Item 4. Information on the Company") + b("Item 4.B.2. Sales by country")
    found = parts("20-F", FOREIGN[0], line + words("Shops"), *FOREIGN[2:])
    assert found["business"].state == "not_found"


def test_the_top_of_a_page_after_a_cut_paragraph_is_not_text() -> None:
    cut = p(LONG + "And this sentence goes on after the end of the page, where it says that")
    top = p("17") + "<hr>" + p("ITEM 1 | Business")
    more = (cut + top + p("there is more of it.")) * 4
    found = parts("10-K", WHOLE[0] + more, *WHOLE[1:])
    assert not any("ITEM 1" in one.text for one in found["business"].passages)


def test_more_words_that_point_elsewhere() -> None:
    said = (
        "We discuss in our Annual Report on Form 10-K the risks. There were no such developments."
    )
    line = b("Item 1A. Risk Factors") + p(said)
    assert states(parts("10-K", WHOLE[0], line, *WHOLE[2:]))["risks"] == "elsewhere"


def test_a_percent_sign_that_is_a_title_keeps_its_column() -> None:
    table = rows("<td></td><td>RMB</td><td>%</td>", "<td>Sales</td><td>5</td><td>40</td>")
    assert blocks(table) == [("table", " | RMB | %\nSales | 5 | 40")]


def test_page_numbers_behind_a_letter() -> None:
    pages = "".join(
        p(LONG) + p(f"Invented Q3 2026 Form 10-Q p.{n}") + "<hr>" for n in range(40, 47)
    )
    assert blocks(pages) == [("text", LONG.strip())] * 7


def test_a_dash_keeps_its_unit() -> None:
    table = rows(
        '<td></td><td colspan="2">2026</td><td colspan="2">2025</td>',
        "<td>Change</td><td>\u2014</td><td>%</td><td>3</td><td>pts.</td>",
    )
    assert blocks(table) == [("table", " | 2026 | 2025\nChange | \u2014% | 3pts.")]


def test_a_part_that_holds_other_items_without_their_numbers_is_not_found() -> None:
    figures = b("Consolidated Financial Statements") + words("Figures")
    end = b("Item 9A. Controls and Procedures") + p("None.")
    assert states(parts("10-K", *WHOLE[:4], figures, end))["management"] == "not_found"
    more = b("Unresolved Staff Comments") + p("None.") + b("Properties") + words("Shops")
    assert states(parts("10-K", *WHOLE[:2], more, *WHOLE[3:]))["risks"] == "not_found"
    for title in ("Properties", "Description of Property"):
        only = b(title) + words("Shops")
        assert states(parts("10-K", *WHOLE[:2], only, *WHOLE[3:]))["risks"] == "not_found"


# --- What the second reader found

AFTER_RISKS = "Unregistered sales of equity securities and use of proceeds"


@pytest.mark.parametrize(
    "line",
    [
        p(f"Item 2. {AFTER_RISKS}"),
        p(f"<i>Item 2. {AFTER_RISKS}</i>"),
        p(f"<b>Item 2.</b> {AFTER_RISKS}"),
        f"<table><tr><td>Item 2.</td><td>{AFTER_RISKS}</td></tr></table>",
    ],
)
def test_the_official_titles_in_small_letters_end_a_part(line: str) -> None:
    found = parts(
        "10-Q",
        p("Item 2. Management's discussion and analysis") + words("View"),
        p("Item 4. Controls and procedures") + words("Controls"),
        p("Item 1A. Risk factors") + words("Risk"),
        line + words("Sales"),
        p("Item 6. Exhibits") + p("None."),
    )
    assert states(found) == {"management": "found", "risks": "found"}
    assert found["management"].passages[-1].text.startswith("View 29.")
    assert found["risks"].passages[-1].text.startswith("Risk 29.")


def test_every_official_title_is_a_heading_with_and_without_its_number() -> None:
    for order, titles in report_parts.TITLES.items():
        for item in order:
            if item.key not in titles:
                continue
            assert report_parts.is_title(titles[item.key]), item
    line = "Directors, senior management and employees"
    for heading in (p(f"Item 6. {line}"), b(f"Item 6. {line}")):
        found = parts("20-F", *FOREIGN[:3], heading + words("Names"), b("Item 8. Financial info"))
        assert found["management"].passages[-1].text.startswith("View 29.")


@pytest.mark.parametrize(
    "title", ["Directors, Senior Management and Employees", "Major Shareholders"]
)
def test_an_official_title_without_its_number_inside_a_part(title: str) -> None:
    more = b(title) + words("Names") + b("Item 8. Financial Information") + p("None.")
    assert states(parts("20-F", *FOREIGN[:3], more))["management"] == "not_found"


@pytest.mark.parametrize("second", ["<td></td><td>5</td>", "<td>$</td><td>5</td>"])
def test_a_missing_figure_does_not_take_the_one_of_the_next_year(second: str) -> None:
    table = rows(
        "<td></td><td>2026</td><td></td><td>2025</td><td></td>",
        f"<td>Impaired</td><td>$</td><td></td>{second}",
        "<td>Sales</td><td>$</td><td>9</td><td>$</td><td>8</td>",
    )
    five = "$5" if "$" in second else "5"
    assert blocks(table) == [("table", f" | 2026 | 2025\nImpaired | $ | {five}\nSales | $9 | $8")]


def test_an_empty_place_that_no_line_uses_does_not_part_a_sign_from_its_figure() -> None:
    table = rows(
        "<td></td><td colspan='3'>2026</td><td colspan='3'>2025</td>",
        "<td>Sales</td><td>$</td><td></td><td>9</td><td>$</td><td></td><td>8</td>",
    )
    assert blocks(table) == [("table", " | 2026 | 2025\nSales | $9 | $8")]


def test_plain_lines_that_look_back_neither_begin_a_part_again_nor_end_it() -> None:
    again = p("Item 8. Financial Statements and Supplementary Data") + words("Middle", 2)
    again += p("Item 1. Business") + words("Late", 60)
    found = parts("10-K", b("Item 1. Business") + words("Early", 12) + again, *WHOLE[1:])
    assert found["business"].passages[0].text.startswith("Early 0.")
    assert found["business"].passages[-1].text.startswith("Late 59.")


@pytest.mark.parametrize("heading", [b("D. Risk Factors"), p("D. Risk Factors")])
def test_the_number_of_the_risks_on_top_of_their_pages(heading: str) -> None:
    risks = heading + words("Early", 20) + "<hr>" + p("Item 3.D. Risk Factors") + words("Late", 20)
    item = b("Item 3. Key Information") + p("A. Reserved") + risks
    found = parts("20-F", item, *FOREIGN[1:])
    assert found["risks"].passages[0].text.startswith("Early 0.")
    assert found["risks"].passages[-1].text.startswith("Late 19.")


def test_a_long_line_of_signs_at_the_end_of_a_page_takes_no_time() -> None:
    begun = time.monotonic()
    page_of(page(p(LONG) + p("|" * 30_000) + "<hr>"))
    assert time.monotonic() - begun < 2


def test_a_plain_line_that_names_the_next_item_and_then_another() -> None:
    lines = p("Item 1B. Unresolved Staff Comments") + words("More", 3) + p("Item 2. Properties")
    whole = [WHOLE[0], WHOLE[1] + lines + words("End"), *WHOLE[2:]]
    found = parts("10-K", *whole)
    assert found["risks"].passages[-1].text.startswith("End 29.")


def test_a_plain_line_before_a_heading_that_stands_on_top_of_a_page() -> None:
    line = p("Item 1A. Risk Factors") + words("Business end", 9) + "<hr>"
    found = parts("10-K", WHOLE[0] + line, *WHOLE[1:])
    assert found["business"].passages[-1].text.startswith("Business end 8.")
    assert found["risks"].passages[0].text.startswith("Risk 0.")


def test_plain_lines_that_name_the_risks_before_their_heading() -> None:
    lines = p("Item 3.D. Risk Factors") + words("Notes", 9)
    lines += p("Item 6. Directors, Senior Management and Employees") + words("More", 3)
    item = b("Item 3. Key Information") + lines + b("D. Risk Factors") + words("Risk")
    found = parts("20-F", item, *FOREIGN[1:])
    assert found["risks"].passages[0].text.startswith("Risk 0.")


def test_the_titles_of_two_columns_do_not_make_them_one() -> None:
    table = rows(
        "<td></td><td>2026</td><td>%</td><td>2025</td><td>%</td>",
        "<td>Europe</td><td>36,794</td><td>49%</td><td>41,193</td><td>50%</td>",
    )
    assert blocks(table) == [
        ("table", " | 2026 | % | 2025 | %\nEurope | 36,794 | 49% | 41,193 | 50%")
    ]
    table = rows(
        "<td></td><td>$</td><td>%</td>",
        "<td>Change</td><td>297</td><td>29</td>",
    )
    assert blocks(table) == [("table", " | $ | %\nChange | 297 | 29")]


def test_a_gap_that_a_wider_figure_covers_does_not_part_a_sign_from_its_figure() -> None:
    table = rows(
        "<td></td><td colspan='3'>2026</td><td colspan='3'>2025</td>",
        "<td>Sales</td><td>$</td><td></td><td>9</td><td>$</td><td></td><td>8</td>",
        "<td>Costs</td><td></td><td colspan='2'>7</td><td></td><td colspan='2'>6</td>",
        "<td>Rate</td><td></td><td></td><td>40</td><td></td><td></td><td>30</td>",
    )
    assert blocks(table) == [
        ("table", " | 2026 | 2025\nSales | $9 | $8\nCosts | 7 | 6\nRate | 40 | 30")
    ]


def test_a_title_of_the_text_behind_the_name_of_an_item_is_kept() -> None:
    line = p(
        "Item 5. Operating and Financial Review and Prospects 3/ Net sales \u2013 Pill segment"
    )
    item = FOREIGN[2] + "<hr>" + line + words("Sales")
    found = parts("20-F", *FOREIGN[:2], item, FOREIGN[3])
    assert any("Net sales" in one.text for one in found["management"].passages)


@pytest.mark.parametrize("title", ["July 27", "Number of shares [1]", "SiO2", "2025 [3]"])
def test_a_title_with_a_number_in_it_is_no_figure(title: str) -> None:
    table = rows(
        f"<td></td><td>{title}</td><td>%</td>",
        "<td>Mine</td><td>9.1</td><td>100.0</td>",
    )
    assert blocks(table) == [("table", f" | {title} | %\nMine | 9.1 | 100.0")]


def test_a_figure_that_stands_over_two_columns_does_not_make_them_one() -> None:
    table = rows(
        "<td></td><td colspan='2'>Sep 30</td><td colspan='2'>Dec 31</td>",
        "<td>Loans</td><td>$</td><td>134</td><td></td><td>137</td>",
        "<td>Limit</td><td>$</td><td colspan='3'>2,662</td>",
    )
    assert blocks(table) == [("table", " | Sep 30 | Dec 31\nLoans | $134 | 137\nLimit | $2,662")]


def test_what_counts_as_a_figure() -> None:
    for text in (
        "5",
        "+5",
        "(22",
        "$(12)",
        "US$5",
        "NT$ 5",
        "3.6 - 4.2",
        "2.1x",
        "7 [1]",
        "\u2014",
    ):
        assert is_figure(text), text
    for text in ("2025", "2025 [3]", "July 27", "SiO2", "Q3", "Note 5", "$", "%", ""):
        assert not is_figure(text), text


def test_a_part_does_not_begin_in_the_contents_when_its_heading_has_no_number() -> None:
    items = [
        ("1", "Business"),
        ("1A", "Risk Factors"),
        ("2", "Properties"),
        ("7", "Management's Discussion and Analysis"),
        ("8", "Financial Statements and Supplementary Data"),
    ]
    contents = "".join(p(f"Item {number}. {title}") for number, title in items)
    body = [b(f"Item {number}. {title}") + words(f"Body{number}") for number, title in items[1:]]
    found = parts("10-K", contents, "<hr>", b("Business") + words("Body1"), *body)
    assert states(found) == {"business": "not_found", "risks": "found", "management": "found"}


def test_a_link_uses_enough_words_to_pass_an_earlier_passage_that_starts_the_same() -> None:
    same = "The company sells its products in many countries through its own"
    finder = Finder([(1, f"{same} shops."), (2, f"{same}  Web site."), (3, "Risks"), (4, "Risks")])
    assert finder.words(1, f"{same} shops.") == "The company sells its products in many countries"
    assert finder.words(2, f"{same}  Web site.") == f"{same} Web"
    assert finder.words(4, "Risks") == "Risks"
