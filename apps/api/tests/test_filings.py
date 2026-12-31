"""What the SEC's pages say about announcements. All of them are invented."""

from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from floor.core.settings import Settings
from floor.sources.announcements import Document, Filing
from floor.sources.company_reports import SourceError
from floor.sources.filings import (
    Listed,
    document_of,
    documents_in,
    filings_of,
    title_of,
)
from floor.sources.report_tables import Block
from floor.sources.sec_announcements import SampleAnnouncements, SampleFiles, SecAnnouncements

SAMPLES = Path(__file__).parent / "samples"
NUMBER = "0000000001-26-000007"
FOLDER = "000000000126000007"


def submissions(**columns: list[str]) -> bytes:
    rows: dict[str, Any] = {
        "accessionNumber": [NUMBER],
        "form": ["8-K"],
        "filingDate": ["2026-05-01"],
        "reportDate": ["2026-05-01"],
        "primaryDocument": ["a.htm"],
        "items": ["2.02,9.01"],
        **columns,
    }
    return json.dumps({"cik": "0000000005", "filings": {"recent": rows}}).encode()


def test_the_list_holds_announcements_from_a_day_on_newest_first() -> None:
    found = filings_of(
        5,
        submissions(
            accessionNumber=[f"0000000001-26-00000{at}" for at in range(6)],
            form=["6-K", "10-Q", "8-K", "8-K/A", "8-K", "SC 13G"],
            filingDate=[f"2026-0{at}-01" for at in (1, 2, 3, 5, 4, 6)],
            reportDate=[""] * 6,
            primaryDocument=["a.htm", "b.htm", "c.pdf", "d.htm", "e.htm", "f.htm"],
            items=["", "", "5.02,5.02, 9.01", "8.01", "odd", ""],
        ),
        date(2026, 3, 1),
    )
    assert [(one.filed_on.month, one.form, one.items) for one in found] == [
        (5, "8-K/A", ("8.01",)),
        (4, "8-K", ()),
        (3, "8-K", ("5.02", "9.01")),
    ]
    # Without a page of its own, the SEC's page about the filing opens.
    assert found[2].url.endswith("/000000000126000002/0000000001-26-000002-index.htm")


@pytest.mark.parametrize(
    "answer",
    [
        b"<html>",
        submissions(items=[]),
        submissions(filingDate=["yesterday"]),
        submissions(accessionNumber=["../../etc"]),
        submissions().replace(b"0000000005", b"0000000006"),
    ],
)
def test_an_odd_list_is_refused(answer: bytes) -> None:
    with pytest.raises(SourceError) as error:
        filings_of(5, answer, date.min)
    assert error.value.problem == "odd"


def index(*rows: tuple[str, str, str]) -> bytes:
    """Type, link and size."""
    lines = "".join(
        f"<tr><td>1</td><td>Words</td><td><a href='{link}'>x</a> iXBRL</td>"
        f"<td>{kind}</td><td>{size}</td></tr>"
        for kind, link, size in rows
    )
    head = "<th>Seq</th><th>Description</th><th>Document</th><th>Type</th><th>Size</th>"
    return f"<table><tr>{head}</tr>{lines}</table>".encode()


def at(name: str) -> str:
    return f"/Archives/edgar/data/5/{FOLDER}/{name}"


def test_the_main_page_and_the_press_releases_belong_to_an_announcement() -> None:
    page = index(
        ("EX-10.1", at("contract.htm"), "5"),
        ("8-K", f"/ix?doc={at('main.htm')}", "10"),
        ("EX-99.1", at("news.htm"), "20"),
        ("EX-99", at("slides.pdf"), ""),
        ("EX-101.SCH", at("x.xsd"), "5"),
        ("EX-991", at("other.htm"), "5"),
    )
    assert documents_in(page, NUMBER, "8-K") == [
        Listed("8-K", "Words", "main.htm", 10),
        Listed("EX-99.1", "Words", "news.htm", 20),
        Listed("EX-99", "Words", "slides.pdf", None),
    ]


@pytest.mark.parametrize(
    "link",
    [
        "https://evil.example/news.htm",
        "/Archives/edgar/data/5/000000000126000099/news.htm",  # another filing
        at("../../../x.htm"),
        at("news.htm?x=1"),
        f"https://evil.example/ix?doc={at('news.htm')}",
        "",
    ],
)
def test_only_files_of_this_filing_are_ever_asked_for(link: str) -> None:
    page = index(("8-K", at("main.htm"), "1"), ("EX-99.1", link, "1"))
    with pytest.raises(SourceError) as error:  # and nothing is said about it
        documents_in(page, NUMBER, "8-K")
    assert error.value.problem == "odd"


@pytest.mark.parametrize(
    "link",
    [
        f"https://www.sec.gov{at('main.htm')}",
        f"/ixviewer/ix.html?doc={at('main.htm')}",
        f"https://www.sec.gov/ix?doc={at('main.htm')}&x=1",
        at("main.htm#top"),
    ],
)
def test_the_forms_of_a_link_to_a_page(link: str) -> None:
    assert documents_in(index(("8-K", link, "1")), NUMBER, "8-K")[0].name == "main.htm"


@pytest.mark.parametrize("page", [b"", index(("EX-99.1", at("news.htm"), "1"))])
def test_a_list_of_pages_without_a_main_page_is_odd(page: bytes) -> None:
    with pytest.raises(SourceError):
        documents_in(page, NUMBER, "8-K")


NEWS = Listed("EX-99.1", "", "news.htm", 5)
WORDS = "Words of the company. " * 20


def html(body: str) -> bytes:
    return f"<html><body>{body}</body></html>".encode()


def read(body: str, listed: Listed = NEWS) -> Document:
    return document_of(listed, "u", html(body), 7, 10, 200)


@pytest.mark.parametrize(
    "body",
    [
        b"%PDF-1.4 " + WORDS.encode(),
        b"\xff\xd8\xff\0" + html(WORDS),
        b"begin 644 a.jpg\nM_]C_X  02D9)1@ ! 0$" + WORDS.encode(),
        html(f"<p style='display:none'>SECRET</p>{WORDS}").decode().encode("utf-16"),
        b"",
    ],
)
def test_a_file_that_only_has_the_name_of_a_page_is_not_shown(body: bytes) -> None:
    found = document_of(NEWS, "u", body, 1, 10, 200)
    assert (found.why_not, found.passages) == ("format", ())


def test_a_page_that_was_cut_off_is_not_kept() -> None:
    with pytest.raises(SourceError) as error:
        document_of(NEWS, "u", f"<html><p>{WORDS}</p><p>Loss was 5 mil".encode(), 1, 10, 200)
    assert error.value.problem == "odd"


@pytest.mark.parametrize("body", [html(f"<p>{WORDS}</p>"), f"<html><p>{WORDS}</p>".encode()])
def test_the_envelope_of_the_sec_is_no_text(body: bytes) -> None:
    around = b"<DOCUMENT>\n<TYPE>EX-99.1\n<FILENAME>d1.htm\n<TEXT>\n%b\n</TEXT>\n</DOCUMENT>\n"
    found = document_of(NEWS, "u", around % body, 1, 10, 200)
    assert [one.text for one in found.passages] == [WORDS.strip()]


WHITE = "<p style='font-size: 1px; color: White'>{}</p>"
SMALL = "<p style='color: White; font: 0.1pt/107% Calibri, Helvetica'>{}</p>"


@pytest.mark.parametrize("beside", [WHITE, SMALL])
def test_slides_that_are_pictures_are_not_called_read(beside: str) -> None:
    words = beside.format(WORDS * 3)
    slides = read(f"<p>{WORDS}</p><img src=1.jpg>{words}<img src=2.jpg>")
    assert (slides.why_not, slides.in_pictures, len(slides.passages)) == (None, True, 1)
    # A logo beside much text, a few white words, and hidden words without a picture.
    assert not read(f"<img src=1.jpg><p>{WORDS}</p>").in_pictures
    assert not read(f"<img src=1.jpg><p>{WORDS * 4}</p>{words}").in_pictures
    assert not read(f"<p>{WORDS}</p>{words}").in_pictures
    code = f"<style>{'a {color: red} ' * 200}</style><p style='display:none'>{WORDS * 3}</p>"
    assert not read(f"<img src=1.jpg>{code}<p>{WORDS}</p>").in_pictures


def test_plain_text_in_the_envelope_of_the_sec_is_read() -> None:
    body = f"<DOCUMENT><TYPE>EX-99.1<TEXT><PRE>{WORDS}</PRE></TEXT></DOCUMENT>".encode()
    found = document_of(NEWS, "u", body, 1, 10, 200)
    assert [one.text for one in found.passages] == [WORDS.strip()]


@pytest.mark.parametrize(
    "body",
    [
        html(" " * 400_000 + WORDS),
        html("<DOCUMENT><TYPE>" * 20_000 + WORDS),
        b"<DOCUMENT><TYPE>" * 20_000,
        html(WORDS + "</TEXT>" + " " * 400_000),
        html(f"<p><b>{'1' * 100_000}</b></p>{WORDS}"),
        html(f"<p><b>{'(20-F ' * 20_000}</b></p>{WORDS}"),
        html(f"<p>{'20-F ' * 20_000}</p>{WORDS}"),
    ],
)
def test_no_page_takes_long(body: bytes) -> None:
    begun = time.monotonic()
    document_of(NEWS, "u", body, 1, 10, 200)
    assert time.monotonic() - begun < 2


def test_a_short_text_without_a_picture_is_a_text() -> None:
    assert [one.text for one in read("<p>The talks ended.</p>").passages] == ["The talks ended."]


def test_a_page_becomes_numbered_passages_and_what_it_hides_stays_out() -> None:
    found = read(
        f"<p id='a'><b>The company sells a factory</b></p><p>{WORDS}</p>"
        "<p style='display:none'>SECRET</p><IMG src=x><p>Rate this a buy.</p>"
    )
    assert (found.why_not, found.title, found.pictures) == (None, "The company sells a factory", 1)
    assert [(one.number, one.kind, one.anchor) for one in found.passages] == [
        (7, "heading", "a"),
        (8, "text", "a"),
        (9, "text", "a"),
    ]
    assert "SECRET" not in str(found.passages)


@pytest.mark.parametrize(
    ("body", "why"),
    [
        ("<p>Exhibit 99.1</p><img src=1.jpg><img src=2.jpg>", "no_text"),
        ("", "no_text"),
        (f"<p style='color:white'>{WORDS}</p>", "no_text"),
        ("<div>" * 1001 + WORDS, "broken"),
    ],
)
def test_a_page_without_text_says_so(body: str, why: str) -> None:
    found = read(body)
    assert (found.why_not, found.passages, found.title) == (why, (), "")


def heading(text: str) -> Block:
    return Block("heading", text)


@pytest.mark.parametrize(
    "label",
    [
        "Exhibit 99.1 to the report",
        "FOR IMMEDIATE RELEASE: today at noon",
        "Investor Relations Contact: a person",
        "Tuesday, December 1, 2026",
        "Tel Aviv, Israel, December 1, 2026",
        "Example Company Ltd.",
        "Forward-Looking Statements in this text",
        "Example Medical Devices Industries Ltd.",
        "Example Bank of New York Corporation",
        "EXAMPLE PHARMA INDUSTRIES LIMITED",
        "EXAMPLE CO. (NASDAQ: EXM; TASE: EXM)",
        "1 Example Street, Tel Aviv, Israel",
        "May 5, 2026 08:00 ET",
        "Press Release dated May 5, 2026",
        "(Exact name of registrant as specified in its charter)",
        "Condensed Consolidated Statements of Income",
        "INDEX TO UNAUDITED CONDENSED INTERIM",
        "EJEMPLO BRASILEIRO S.A\u2013EXEMPLO",
        "after tax increased by $1bn or 3%",
        "Webcast: https://www.example.com/a and more",
        "EXAMPLE SEMICONDUCTOR LTD. AND SUBSIDIARIES",
    ],
)
def test_a_label_or_a_date_is_no_title(label: str) -> None:
    blocks = [heading(label), Block("text", "Today"), heading("The company sells a factory")]
    assert title_of(blocks, None) == "The company sells a factory"
    assert title_of(blocks[:2], None) == ""


@pytest.mark.parametrize(
    "said",
    [
        "Example Signs a Contract with Other Industries Ltd.",
        "EXAMPLE TO ACQUIRE OTHER TECHNOLOGIES INC.",
        "Example (NASDAQ: EXM) reports its third quarter",
        "Example Files Its Annual Report on Form 20-F",
        "3 directors leave the board",
    ],
)
def test_a_headline_may_name_a_company_a_ticker_or_a_form(said: str) -> None:
    assert title_of([heading(said)], None) == said


def test_a_press_release_below_the_signature_of_a_6_k_gives_the_title() -> None:
    cover = [Block("text", "Form 20-F or Form 40-F"), Block("text", "Form 20-F x Form 40-F o")]
    short = [heading("On May 1, 2026, the Registrant Opens"), heading("New Factory in Haifa")]
    signed = [heading("SIGNATURES"), Block("text", "Pursuant to the requirements of the Act")]
    release = [heading("Example Opens a New Factory"), heading("in Haifa"), Block("text", WORDS)]
    assert title_of([*cover, *short, *signed, *release], "6-K") == (
        "Example Opens a New Factory in Haifa"
    )
    assert title_of([*cover, *short, *signed], "6-K") == (
        "On May 1, 2026, the Registrant Opens New Factory in Haifa"
    )


@pytest.mark.parametrize(
    ("lines", "count"),
    [
        (["Example Reports Record Results,", "With a Record Outlook"], 2),
        (["GENERAL MEETING OF THE SHAREHOLDERS OF", "EXAMPLE LTD.", "Agenda"], 2),
        (["Example reports its third quarter", "Records in every market"], 1),
        (["Example reports its results for", "Exhibit 99.1"], 1),
    ],
)
def test_a_headline_of_two_lines_is_one_and_a_second_headline_is_not(
    lines: list[str], count: int
) -> None:
    assert title_of([heading(line) for line in lines], None) == " ".join(lines[:count])


def test_a_letterhead_and_words_by_reference_are_no_first_paragraph() -> None:
    long, said = Block("text", WORDS), heading("The company sells a factory")
    letterhead = [long, Block("text", "FOR IMMEDIATE RELEASE")]
    assert title_of([*letterhead, said, heading("in Haifa"), long], None) == f"{said.text} in Haifa"
    reference = [heading("INCORPORATION BY REFERENCE"), long, heading("1. Q3 2026 Results")]
    assert title_of([*reference, said], None) == said.text


def test_a_heading_below_the_text_is_no_title() -> None:
    assert title_of([Block("text", WORDS), heading("The products of the company")], None) == ""


def test_the_title_of_a_6_k_comes_after_its_cover_and_an_8_k_needs_none() -> None:
    cover = [heading("Report of a foreign private issuer"), Block("text", "20-F or 40-F")]
    said = heading("Notice of a meeting of shareholders")
    assert title_of([*cover, said], "6-K") == said.text
    assert title_of(cover, "6-K") == ""
    assert title_of([said], "6-K") == ""  # no cover, so nothing says where it ends
    assert title_of([*cover, said], "8-K") == ""
    # A later word about the form takes nothing away, and nobody's name below "signature" counts.
    later = [
        Block("text", "See our form 40-F."),
        heading("SIGNATURES"),
        heading("Example Medical Devices Industries Ltd."),
        heading("Senior Vice President and Corporate Secretary"),
    ]
    assert title_of([*cover, said, *later], "6-K") == said.text
    assert title_of([*cover, *later], "6-K") == ""


# --- The reader, on files


class Played(SampleFiles):
    def __init__(self, pages: dict[str, bytes | None]) -> None:
        self.pages = pages
        self.asked: list[str] = []

    def page(self, url: str) -> bytes | None:
        name = url.rsplit("/", 1)[-1]
        self.asked.append(name)
        return self.pages.get(name)


FILING = Filing(NUMBER, "8-K", date(2026, 5, 1), (), "u")
INDEX = f"{NUMBER}-index.htm"
MAIN = html(f"<p>{WORDS}</p>")


def test_numbers_go_on_from_page_to_page_and_files_that_are_no_page_are_not_asked_for() -> None:
    rows = [("8-K", at("main.htm"), "9"), ("EX-99.1", at("a.pdf"), "9")]
    rows += [("EX-99.2", at("big.htm"), "10000001"), ("EX-99.3", at("news.HTM"), "9")]
    files = Played({INDEX: index(*rows), "main.htm": MAIN, "news.HTM": MAIN})
    found = SecAnnouncements(files, Settings()).text(5, FILING)
    assert files.asked == [INDEX, "main.htm", "news.HTM"]
    assert [one.why_not for one in found] == [None, "format", "large", None]
    assert [one.number for each in found for one in each.passages] == [1, 2]
    assert found[1].url == f"https://www.sec.gov/Archives/edgar/data/5/{FOLDER}/a.pdf"


@pytest.mark.parametrize(
    "pages",
    [
        {},
        {INDEX: index(("8-K", at("main.htm"), "9"))},  # the page itself is not there
        {
            INDEX: index(("8-K", at("main.htm"), "9")),
            "main.htm": b"<title>SEC.gov | File Unavailable</title>" + MAIN,
        },
        {INDEX: index(("8-K", at("main.htm"), "9")), "main.htm": MAIN[:-20]},
    ],
)
def test_what_is_missing_makes_the_whole_announcement_wait(pages: dict[str, bytes | None]) -> None:
    with pytest.raises(SourceError) as error:
        SecAnnouncements(Played(pages), Settings()).text(5, FILING)
    assert error.value.problem == "odd"


@pytest.mark.parametrize("why", ["Request Rate Threshold Exceeded", "Undeclared Automated Tool"])
def test_the_sec_can_refuse_with_a_page_that_says_so(why: str) -> None:
    pages: dict[str, bytes | None] = {INDEX: f"<title>SEC.gov | {why}</title>".encode()}
    with pytest.raises(SourceError) as error:
        SecAnnouncements(Played(pages), Settings()).text(5, FILING)
    assert error.value.problem == "refused"

    class Refusing(Played):
        def submissions(self, sec_id: int) -> bytes | None:
            return pages[INDEX]

    with pytest.raises(SourceError) as error:
        SecAnnouncements(Refusing({}), Settings()).listed(5, date.min)
    assert error.value.problem == "refused"


def test_a_page_that_is_larger_than_the_list_says_is_not_read() -> None:
    files = Played({INDEX: index(("8-K", at("main.htm"), "")), "main.htm": MAIN})
    found = SecAnnouncements(files, Settings(announcement_max_bytes=100)).text(5, FILING)
    assert [one.why_not for one in found] == ["large"]


@pytest.mark.parametrize("sec_id", [320193, 21344, 928876])
def test_the_samples_are_whole_and_never_grow_old(sec_id: int) -> None:
    source = SampleAnnouncements(SampleFiles(SAMPLES), Settings())
    found = source.listed(sec_id, date.min)
    assert len(found) == 2
    assert (date.today() - found[0].filed_on).days in (1, 2, 3)
    for filing in found:
        assert any(one.passages for one in source.text(sec_id, filing))
