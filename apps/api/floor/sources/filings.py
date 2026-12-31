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
from floor.sources.company_reports import Passage, Problem, SourceError
from floor.sources.report_page import decoded, one_line, page_of, visible
from floor.sources.report_tables import Block
from floor.sources.sec_answers import Filings, parsed, report_url

FORMS = frozenset({"8-K", "8-K/A", "6-K", "6-K/A"})
ITEM = re.compile(r"\d{1,2}\.\d{2}", re.A)

ARCHIVE = "https://www.sec.gov/Archives/edgar/data"
LINK = re.compile(
    r"(?:https://www\.sec\.gov)?(?:/ix(?:viewer/ix\.html)?\?doc=)?"
    r"/Archives/edgar/data/\d+/(\d{18})/([\w-][\w.-]*)(?:[&#].*)?",
    re.A,
)
PAGE = re.compile(r".+\.html?", re.I)
PRESS_RELEASE = re.compile(r"EX-99(\W.*)?", re.I)
# A page of the site itself, such as one that says why it does not answer, came with "all is well".
OF_THE_SITE = re.compile(rb"<title>\s*SEC\.gov\s*\|([^<]*)", re.I)
A_REFUSAL = re.compile(rb"rate|threshold|undeclared|automated|denied|blocked", re.I)
# The SEC can put a page into an envelope: what it is, before it, and two words of its own after.
# Each pattern is tried at one place only: a search through a long page could take minutes.
ENVELOPE = re.compile(
    rb"<DOCUMENT>\s*<TYPE>[^<]*(<(SEQUENCE|FILENAME|DESCRIPTION)>[^<]*)*<TEXT>", re.I
)
ITS_END = re.compile(rb"</TEXT>\s*</DOCUMENT>", re.I)
A_PAGE = re.compile(rb"<(html|body|div|p|pre|table|font|center|br)\b", re.I)
A_FILE = re.compile(rb"\s*(<pdf>\s*)?(%PDF|begin \d{3} )", re.I)  # also written out as letters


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
    name: str  # of the file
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
            kind = cells["type"].text
            if kind.upper() != form and not PRESS_RELEASE.fullmatch(kind):
                continue
            place = LINK.fullmatch(cells["document"].link)
            if not place or place[1] != folder:
                # Nothing is said about a file that we cannot name, and no other site is asked.
                raise SourceError("odd", f"{number}: a link to one of its pages is odd")
            size = cells.get("size", Cell("", "")).text
            found.append(
                Listed(
                    kind=kind,
                    description=cells.get("description", Cell("", "")).text,
                    name=place[2],
                    size=int(size) if re.fullmatch(r"\d{1,15}", size, re.A) else None,
                )
            )
    main = next((one for one in found if one.kind.upper() == form), None)
    if main is None:
        raise SourceError("odd", f"{number}: the list of its pages has no main page")
    return [main, *(one for one in found if PRESS_RELEASE.fullmatch(one.kind))]


def url_in(sec_id: int, number: str, name: str = "") -> str:
    """The file, or without a name the SEC's page about the filing."""
    return f"{ARCHIVE}/{sec_id}/{number.replace('-', '')}/{name or f'{number}-index.htm'}"


def is_page(name: str) -> bool:
    return bool(PAGE.fullmatch(name))


def refuse_page_of_the_site(body: bytes, what: str) -> None:
    if found := OF_THE_SITE.search(body[:4000]):
        problem: Problem = "refused" if A_REFUSAL.search(found[1]) else "odd"
        raise SourceError(problem, f"{what}: a page of the site instead")


# --- The text of one


def without_envelope(body: bytes) -> tuple[bytes, bool]:
    """The page itself, and whether the end of an envelope stood behind it."""
    body = body.strip()
    if begun := ENVELOPE.match(body):
        body = body[begun.end() :]
    at = body.upper().rfind(b"</TEXT>", len(body) - 100 if len(body) > 100 else 0)
    if at >= 0 and ITS_END.fullmatch(body, at):
        return body[:at], True
    return body, False


def document_of(
    listed: Listed, url: str, body: bytes, first: int, seconds: float, least: int
) -> Document:
    """`first`: the number of its first passage. With pictures, fewer than `least` signs are only
    their label. A page without its end was cut off, and is asked for again."""
    body, enveloped = without_envelope(body)
    if b"\0" in body or A_FILE.match(body) or not A_PAGE.search(body):
        return Document(listed.kind, listed.description, url, "format")  # only named like a page
    pictures = len(re.findall(rb"<img\b", body, re.I))
    try:
        page = page_of(body, seconds)
    except ValueError:
        return Document(listed.kind, listed.description, url, "broken", pictures=pictures)
    if not page.whole and not enveloped:
        raise SourceError("odd", f"{listed.name}: the page has no end")
    blocks = page.blocks
    size = sum(len(block.text) for block in blocks)
    if size < (least if pictures else 1):
        return Document(listed.kind, listed.description, url, "no_text", pictures=pictures)
    is_main = not PRESS_RELEASE.fullmatch(listed.kind)
    return Document(
        *(listed.kind, listed.description, url, None),
        title=title_of(blocks, listed.kind if is_main else None),
        pictures=pictures,
        # Slides are often pictures, with their words beside them in white or without a size. Those
        # words stay out, as nobody sees them, but they tell how much the pictures say.
        in_pictures=pictures > 0 and page.unseen > size,
        passages=tuple(
            Passage(number, block.kind, block.text, block.anchor)
            for number, block in enumerate(blocks, start=first)
        ),
    )


# Headings that are no headline. A headline that is lost only means that its kind is shown; a label
# in its place would stay for good.
NO_TITLE = re.compile(
    r"\W*(exhibit|ex-|contacts?\b|(investor|media|press|public) (relations|contact|inquir)"
    r"|(for )?immediate|for (further|more|additional) info|table of contents|contents\b|index\b"
    r"|incorporat|(press|news|media) release\b(?!\s*:)|news\W*$|about |source:|page \d|note:"
    r"|form \d{1,2}-?[kfq]|(united states|securities and exchange|washington)|date[d:]|item \d"
    r"|safe harbor|forward.looking|explanatory note|commission file|indicate by|if .?yes"
    r"|\(?(exact )?name of|\(?address of|\(?translation of|report of foreign|report of a foreign"
    r"|for the month|by:|/s/|name:|title:|p\.?\s?o\.?\s?box|tel(ephone)?\b|www\.|https?:"
    r"|(un)?audited|(interim |condensed |consolidated )+\w*\s*(financial|statement|balance|income))"
    r"|.*\b20-?F\b.*\b40-?F\b",
    re.I,
)
A_DATE = re.compile(
    r"\W*(\w+[,.]? ){0,4}?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\.? \d{1,2},? \d{4}"
    r"(\W+(at )?\d{1,2}([:.]\d\d)?\W*([ap]\.?m\b\.?)?(\W*\w{2,8}){0,2})?\W*",
    re.I,
)
AN_ADDRESS = re.compile(
    r"\W*\d+[\w/-]*,? .*\b(street|st|road|rd|avenue|ave|boulevard|blvd|drive|way|lane|floor|suite"
    r"|park|plaza|square|highway|parkway)\b.*",
    re.I,
)
A_TICKER = re.compile(r"[(\[][^)\]]*\b(nasdaq|nyse|tase|amex|otc\w*|tsx|lse)\b[^)\]]*[)\]]", re.I)
A_NAME = re.compile(
    r".*\b(ltd|limited|inc|incorporated|corp|corporation|company|co|plc|llc|lp|n\.?v|s\.?a|a\.?g|se"
    r"|group|holdings?|trust|bancorp|bank|industries|partners|technologies)\b\W*"
    r"((and|&) (its )?subsidiar\w+\W*)?([-\u2013\u2014]\W*\w+\W*)?",
    re.I,
)
# A name says nothing that happened. "To" and most verbs of headlines do.
SAYS_SOMETHING = re.compile(
    r"\b(to|will|with|for|from|by|in|its|(?!(un|lim)ited|(consolid|integr|incorpor)ated|advanced)\w+ed|announc\w*|reports?|acquir\w*|signs?|buys?|sells?"
    r"|wins?|names?|appoints?|enters?|launch\w*|receiv\w*|complet\w*|declar\w*|join\w*|merg\w*"
    r"|files?|invests?|takes?|gets?|makes?|raises?|expands?|selects?|awards?|notice|results?)\b",
    re.I,
)
NO_START = re.compile(r"\W*[a-z]{2}|.*(https?:|www\.)", re.S)  # the rest of a line, or an address
A_POST = re.compile(r".*\b(officer|president|secretary|counsel|director|chairman)\b\W*", re.I)
THE_END = re.compile(r"\W*(signatures?\W*$|pursuant to the requirements of)", re.I)
# A headline of two lines is often two headings. Only when the words say so are they one.
GOES_ON = re.compile(r".*(,|-|\b(a|an|and|as|at|by|for|from|in|its|of|on|or|the|to|with))", re.I)
GOES_BEFORE = re.compile(r"(and|as|at|by|for|from|in|of|on|or|to|with)\b|[a-z]{3}")
ONE_SENTENCE = re.compile(r"on .{5,20}, the registrant\b", re.I)
FOR_RELEASE = re.compile(r"\W*for immediate release\W*", re.I)
BY_REFERENCE = re.compile(r"\W*incorporat\w* by reference", re.I)
A_PARAGRAPH = 300  # signs. The headline stands before the first one.
LOOK_FOR_TITLE = 40  # blocks from the start; further down it is the name of a chapter
LONGEST_TITLE = 500  # signs. More is no headline, and slow to compare with the patterns above.
LEAST_WORDS = 4  # with fewer it is a name or a label


def is_headline(text: str) -> bool:
    if len(text) > LONGEST_TITLE:
        return False
    if (
        NO_START.match(text)
        or NO_TITLE.match(text)
        or A_DATE.fullmatch(text)
        or AN_ADDRESS.fullmatch(text)
    ):
        return False
    said = A_TICKER.sub(" ", text)
    if len(re.findall(r"[^\W\d_]+", said)) < LEAST_WORDS:
        return False
    is_name = A_NAME.fullmatch(said) or A_POST.fullmatch(said)
    return not is_name or bool(SAYS_SOMETHING.search(said))


def title_of(blocks: Iterable[Block], main: str | None) -> str:
    """The first heading that says something, in the page's own words. Empty when none does."""
    found = list(blocks)
    if main is None:
        return headline_in(found)
    if not main.upper().startswith("6-K"):
        return ""  # the SEC's own words for its items say what an 8-K is
    # The cover asks whether the company files on form 20-F or 40-F. Its words come after. The
    # press release itself often stands below the signature.
    cover = next((at for at, one in enumerate(found) if re.search(r"40-?F", one.text)), None)
    if cover is None:
        return ""
    found = found[cover + 1 :]
    end = next((at for at, one in enumerate(found) if THE_END.match(one.text)), len(found))
    return headline_in(found[end:]) or headline_in(found[:end])


def headline_in(blocks: list[Block]) -> str:
    """Before the first paragraph. The letterhead above "for immediate release" is none, and
    neither is what stands under "incorporation by reference"."""
    for at, block in enumerate(blocks[:LOOK_FOR_TITLE]):
        if FOR_RELEASE.fullmatch(block.text[:LONGEST_TITLE]):
            blocks = blocks[at + 1 :]
            break
    by_reference = False
    for at, block in enumerate(blocks[:LOOK_FOR_TITLE]):
        if block.kind == "heading":
            by_reference = bool(BY_REFERENCE.match(block.text))
            if is_headline(block.text):
                return with_next_lines(block.text, blocks[at + 1 : at + 4])
        elif (
            len(block.text) >= A_PARAGRAPH
            and not by_reference
            and not NO_TITLE.match(block.text[:LONGEST_TITLE])
        ):
            break
    return ""


def with_next_lines(title: str, after: list[Block]) -> str:
    whole = ONE_SENTENCE.match(title)
    for block in after:
        if block.kind != "heading" or len(title) + len(block.text) > LONGEST_TITLE:
            break
        if NO_TITLE.match(block.text) or THE_END.match(block.text):
            break
        if not (whole or GOES_ON.fullmatch(title) or GOES_BEFORE.match(block.text)):
            break
        title = f"{title} {block.text}"
    return title
