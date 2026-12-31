"""Reads what the SEC says about announcements: which there are, which pages belong to one, and
the text of a page.

Pure: no network, no database. The text itself is found by the same rules as that of a report
(report_page.py). But an announcement has no fixed parts, so all that a reader sees is kept.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date
from html.parser import HTMLParser
from typing import NamedTuple

from pydantic import BaseModel

from floor.sources.announcements import Document, Filing
from floor.sources.company_reports import Passage, SourceError
from floor.sources.report_page import decoded, one_line, page_of, visible
from floor.sources.report_tables import Block
from floor.sources.sec_answers import Filings, parsed, report_url

FORMS = frozenset({"8-K", "8-K/A", "6-K", "6-K/A"})
ITEM = re.compile(r"\d{1,2}\.\d{2}", re.A)

ARCHIVE = "https://www.sec.gov/Archives/edgar/data"
LINK = re.compile(r"(?:/ix\?doc=)?/Archives/edgar/data/\d+/(\d{18})/([\w-][\w.-]*)", re.A)
PAGE = re.compile(r".+\.html?", re.I)
PRESS_RELEASE = re.compile(r"EX-99(\W.*)?", re.I)
# A page of the site itself, such as one that says why it does not answer, came with "all is well".
OF_THE_SITE = re.compile(rb"<title>\s*SEC\.gov\s*\|", re.I)


# --- Which announcements there are


class Announced(Filings):
    items: list[str]


class AnnouncedPart(BaseModel):
    recent: Announced


class Submissions(BaseModel):
    cik: int
    filings: AnnouncedPart


def filings_of(sec_id: int, submissions: bytes, since: date) -> tuple[Filing, ...]:
    """The SEC puts at least a year of filings in this answer, for the busiest companies too."""
    answer = parsed(Submissions, submissions, "submissions")
    if answer.cik != sec_id:
        raise SourceError("odd", "submissions: of another company")
    rows = answer.filings.recent
    columns = (rows.accessionNumber, rows.form, rows.filingDate, rows.items, rows.primaryDocument)
    if len({len(column) for column in columns}) != 1:
        raise SourceError("odd", "submissions: columns of different length")
    found = [
        Filing(
            *(number, form, filed_on),
            tuple(dict.fromkeys(ITEM.findall(items))),
            report_url(sec_id, number, document),
        )
        for number, form, filed_on, items, document in zip(*columns, strict=True)
        if form in FORMS and filed_on >= since
    ]
    return tuple(sorted(found, key=lambda one: (one.filed_on, one.number), reverse=True))


# --- Which pages belong to one


class Listed(NamedTuple):
    kind: str
    description: str
    name: str  # of the file; empty: the index gives none that we would ask for
    size: int | None


class Cell(NamedTuple):
    text: str
    link: str


class IndexReader(HTMLParser):
    """The rows of the tables on the SEC's page about one filing."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[Cell]]] = []
        self.words: list[str] | None = None  # of the open cell
        self.link = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self.end_cell()
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self.end_cell()
            self.tables[-1].append([])
        elif tag in ("td", "th") and self.tables and self.tables[-1]:
            self.end_cell()
            self.words = []
        elif tag == "a" and self.words is not None and not self.link:
            self.link = dict(attrs).get("href") or ""

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th", "tr", "table"):
            self.end_cell()

    def handle_data(self, data: str) -> None:
        if self.words is not None:
            self.words.append(data)

    def end_cell(self) -> None:
        if self.words is not None:
            self.tables[-1][-1].append(Cell(one_line(visible("".join(self.words))), self.link))
        self.words, self.link = None, ""


def documents_in(index: bytes, number: str, form: str) -> list[Listed]:
    """The main page and the press releases (exhibits 99), in the order of the SEC's page."""
    reader = IndexReader()
    reader.feed(decoded(index))
    reader.close()
    folder = number.replace("-", "")
    found: list[Listed] = []
    for table in reader.tables:
        if not table:
            continue
        names = [cell.text.lower() for cell in table[0]]
        if not {"document", "type"} <= set(names):
            continue
        for row in table[1:]:
            if len(row) != len(names):
                raise SourceError("odd", f"{number}: the list of its pages has an odd line")
            cells = dict(zip(names, row, strict=True))
            place = LINK.fullmatch(cells["document"].link)
            size = cells.get("size", Cell("", "")).text
            found.append(
                Listed(
                    kind=cells["type"].text,
                    description=cells.get("description", Cell("", "")).text,
                    name=place[2] if place and place[1] == folder else "",
                    size=int(size) if re.fullmatch(r"\d{1,15}", size, re.A) else None,
                )
            )
    main = next((one for one in found if one.kind.upper() == form), None)
    if main is None:
        raise SourceError("odd", f"{number}: the list of its pages has no main page")
    return [main, *(one for one in found if PRESS_RELEASE.fullmatch(one.kind))]


def url_in(sec_id: int, number: str, name: str) -> str:
    """The file, or the SEC's page about the filing when the file has no name we trust."""
    return f"{ARCHIVE}/{sec_id}/{number.replace('-', '')}/{name or f'{number}-index.htm'}"


def is_page(name: str) -> bool:
    return bool(PAGE.fullmatch(name))


def refuse_page_of_the_site(body: bytes, what: str) -> None:
    if OF_THE_SITE.search(body[:4000]):
        raise SourceError("odd", f"{what}: a page of the site instead")


# --- The text of one


def document_of(
    listed: Listed, url: str, body: bytes, first: int, seconds: float, least: int
) -> Document:
    """`first`: the number of its first passage. Fewer than `least` signs are only the label of a
    page whose content is pictures."""
    pictures = len(re.findall(rb"<img\b", body, re.I))
    try:
        blocks = page_of(body, seconds).blocks
    except ValueError:
        return Document(listed.kind, listed.description, url, "broken", pictures=pictures)
    if sum(len(block.text) for block in blocks) < least:
        return Document(listed.kind, listed.description, url, "no_text", pictures=pictures)
    is_main = not PRESS_RELEASE.fullmatch(listed.kind)
    return Document(
        *(listed.kind, listed.description, url, None),
        title=title_of(blocks, listed.kind if is_main else None),
        pictures=pictures,
        passages=tuple(
            Passage(number, block.kind, block.text, block.anchor)
            for number, block in enumerate(blocks, start=first)
        ),
    )


NO_TITLE = re.compile(
    r"\W*(exhibit|ex-|contacts?\b|(investor|media|press|public) (relations|contact|inquir)"
    r"|(for )?immediate|for (further|more|additional) info|signatures?\W*$|table of contents"
    r"|incorporat|(press|news|media) release\W*$|news\W*$|about |source:|page \d|note:"
    r"|form (6|8)-?k|(united states|securities and exchange|washington)|date[d:]|item \d"
    r"|safe harbor|forward.looking|explanatory note)",
    re.I,
)
A_DATE = re.compile(
    r"\W*(\w+[,.]? ){0,4}?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\.? \d{1,2},? \d{4}"
    r"\W*",
    re.I,
)
LOOK_FOR_TITLE = 40  # blocks from the start; further down it is the name of a chapter
LEAST_WORDS = 4  # with fewer it is a name or a label


def title_of(blocks: Iterable[Block], main: str | None) -> str:
    """The first heading that says something, in the page's own words. Empty when none does."""
    found = list(blocks)
    if main is not None:
        if not main.upper().startswith("6-K"):
            return ""  # the SEC's own words for its items say what an 8-K is
        # The cover asks whether the company files on form 20-F or 40-F. Its words come after.
        cover = [at for at, one in enumerate(found) if re.search(r"40-?F", one.text)]
        if not cover:
            return ""
        found = found[cover[-1] + 1 :]
    for block in found[:LOOK_FOR_TITLE]:
        if (
            block.kind == "heading"
            and len(block.text.split()) >= LEAST_WORDS
            and not NO_TITLE.match(block.text)
            and not A_DATE.fullmatch(block.text)
        ):
            return block.text
    return ""
