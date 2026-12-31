"""What the SEC's pages say about announcements. All of them are invented."""

from __future__ import annotations

import json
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
        "",
    ],
)
def test_only_files_of_this_filing_are_ever_asked_for(link: str) -> None:
    page = index(("8-K", at("main.htm"), "1"), ("EX-99.1", link, "1"))
    assert documents_in(page, NUMBER, "8-K")[1].name == ""


@pytest.mark.parametrize("page", [b"", index(("EX-99.1", at("news.htm"), "1"))])
def test_a_list_of_pages_without_a_main_page_is_odd(page: bytes) -> None:
    with pytest.raises(SourceError):
        documents_in(page, NUMBER, "8-K")


NEWS = Listed("EX-99.1", "", "news.htm", 5)
WORDS = "Words of the company. " * 20


def read(body: str, listed: Listed = NEWS) -> Document:
    return document_of(listed, "u", body.encode(), 7, 10, 200)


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
    ],
)
def test_a_label_or_a_date_is_no_title(label: str) -> None:
    blocks = [heading(label), Block("text", WORDS), heading("The company sells a factory")]
    assert title_of(blocks, None) == "The company sells a factory"
    assert title_of(blocks[:2], None) == ""


def test_the_title_of_a_6_k_comes_after_its_cover_and_an_8_k_needs_none() -> None:
    cover = [heading("Report of a foreign private issuer"), Block("text", "20-F or 40-F")]
    said = heading("Notice of a meeting of shareholders")
    assert title_of([*cover, said], "6-K") == said.text
    assert title_of(cover, "6-K") == ""
    assert title_of([said], "6-K") == ""  # no cover, so nothing says where it ends
    assert title_of([*cover, said], "8-K") == ""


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
MAIN = f"<p>{WORDS}</p>".encode()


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
        {INDEX: b"<html><title>SEC.gov | Undeclared Automated Tool</title>"},
        {
            INDEX: index(("8-K", at("main.htm"), "9")),
            "main.htm": b"<title>SEC.gov | File Unavailable</title>" + MAIN,
        },
    ],
)
def test_what_is_missing_makes_the_whole_announcement_wait(pages: dict[str, bytes | None]) -> None:
    with pytest.raises(SourceError) as error:
        SecAnnouncements(Played(pages), Settings()).text(5, FILING)
    assert error.value.problem == "odd"


@pytest.mark.parametrize("sec_id", [320193, 21344, 928876])
def test_the_samples_are_whole_and_never_grow_old(sec_id: int) -> None:
    source = SampleAnnouncements(SampleFiles(SAMPLES), Settings())
    found = source.listed(sec_id, date.min)
    assert len(found) == 2
    assert (date.today() - found[0].filed_on).days in (1, 2, 3)
    for filing in found:
        assert any(one.passages for one in source.text(sec_id, filing))
