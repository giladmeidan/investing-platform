"""Turns the page of a report into blocks of plain text, as a reader of the page sees them.

Pure: no network, no database. A block is a heading, a paragraph or a table. What the page hides
is left out: only what a person can see may count as the company's words. Nothing of the page's
own code is kept, except the names of its places (anchors), and those only when they are plain.
"""

from __future__ import annotations

import re
import time
import unicodedata
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser

from floor.sources.report_style import PLAIN, Line, Rules, color_of, look_of, names_of
from floor.sources.report_tables import HEADING_CHARS, Block, Table, blocks_of, is_mark

BLOCKS = frozenset(
    (
        "address article aside blockquote body center dd details div dl dt fieldset footer "
        "form h1 h2 h3 h4 h5 h6 header html li main nav ol p pre section summary table tbody "
        "td tfoot th thead tr ul"
    ).split()
)
HEADINGS = frozenset("h1 h2 h3 h4 h5 h6".split())
INLINE = frozenset("span font b i u a strong em sup sub small big".split())
EMPTY = frozenset(  # tags without an end
    "area base br col embed hr img input link meta param source track wbr".split()
)
NEVER_SHOWN = frozenset(
    "script style noscript template head title ix:header ix:hidden iframe object svg math "
    "select textarea button canvas audio video".split()
)
# A new one of these ends an open one of the same kind, although the page does not say so.
ENDS: dict[str, frozenset[str]] = {
    "p": frozenset({"p"}),
    "li": frozenset({"li", "p"}),
    "td": frozenset({"td", "th", "p"}),
    "th": frozenset({"td", "th", "p"}),
    "tr": frozenset({"tr", "td", "th", "p"}),
}
FENCES = frozenset({"table", "ul", "ol", "div", "body"})  # and that search stops here

ANCHOR = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.:-]{0,199}")

# A printed line that begins like this is never the rest of the line above.
STARTS_ANEW = re.compile(
    r"[\u2022\u25cf\u25aa\u2013\u2014]|\(?\w{1,2}[).] |(part [iv]+\W*)?items? ?\d", re.I
)

# More than any real page has. A page made to waste time is refused.
MAX_DEPTH = 1000
MAX_TABLES_INSIDE = 30
MAX_BLOCKS = 500_000
MAX_PARAGRAPH = 20_000  # a longer one is not put together with the next


@dataclass(frozen=True)
class Link:
    row: str  # the text of the line it stands in
    text: str
    to: str
    block: int  # how many blocks came before it


@dataclass(frozen=True)
class Page:
    blocks: tuple[Block, ...]
    links: tuple[Link, ...]
    breaks: frozenset[int]  # a page of the paper ends before these blocks
    whole: bool  # it has its end
    unseen: int = 0  # signs left out because they are white, clear or have no size


@dataclass(frozen=True)
class Element:
    tag: str = ""
    hidden: bool = False
    closed: bool = False  # only its title can be seen, until a click
    sizeless: bool = False
    color: str = "other"
    dark: bool = False  # what it stands on: white text can be seen there
    bold: bool = False
    raised: bool = False
    line: Line | None = None  # where on the page it stands, if each printed line has a place
    around: frozenset[str] = frozenset()  # it and those it is in, as far as the rules name them

    @property
    def is_seen(self) -> bool:
        return not (
            self.hidden
            or self.closed
            or self.sizeless
            or self.color == "clear"
            or (self.color == "white" and not self.dark)
        )


OUTSIDE = Element()


@dataclass(frozen=True)
class Piece:
    text: str
    bold: bool
    raised: bool


@dataclass
class Draft:
    """One paragraph while it is being read."""

    pieces: list[Piece] = field(default_factory=list)
    places: list[str] = field(default_factory=list)
    links: list[tuple[int, str]] = field(default_factory=list)  # which piece, and to where
    line: Line | None = None


def visible(text: str) -> str:
    """Without signs that nobody sees: they could carry words only a machine reads."""
    if text.isascii():
        return text.replace("\0", "")
    return "".join(
        " "
        if (kind := unicodedata.category(sign)) in ("Zs", "Zl", "Zp")
        else ""
        if kind in ("Cf", "Co", "Cn", "Cs") or (kind == "Cc" and not sign.isspace())
        else sign
        for sign in text
    )


def one_line(text: str) -> str:
    return " ".join(text.split())


def lowered(pieces: list[Piece]) -> list[Piece]:
    """A raised number is a mark of a note, and must not become a part of the number before it. It
    gets the signs [ and ], because (3) is how a report writes minus 3."""
    found: list[Piece] = []
    before = ""
    for at, piece in enumerate(pieces):
        text = piece.text
        note = text.strip()
        if piece.raised and re.fullmatch(r"\(?(\d{1,3}|[a-z*\u2020\u2021])\)?", note):
            if re.search(r"\b(k|c|m)?m$|\bft$", before) and note in ("2", "3"):
                text = f"^{note}"
            else:
                after = next((one.text for one in pieces[at + 1 :] if one.text), "")
                text = f" [{note.strip('()')}]" + (" " if after[:1].isalnum() else "")
        found.append(Piece(text, piece.bold, piece.raised))
        before = text or before
    return found


class Reader(HTMLParser):
    def __init__(self, seconds: float) -> None:
        super().__init__(convert_charrefs=True)
        self.until = time.monotonic() + seconds
        self.steps = 0
        self.stack: list[Element] = []
        self.open: Counter[str] = Counter()
        self.blocks: list[Block] = []
        self.made = 0
        self.links: list[Link] = []
        self.breaks: set[int] = set()
        self.draft = Draft()
        self.tables: list[Table] = []
        self.anchor = ""
        self.last_line: Line | None = None  # of the last block, if it has one
        self.waiting: list[str] = []  # named places before any text
        self.newlines = 0
        self.link: str | None = None
        self.rules = Rules()  # what the page's own style says
        self.css: list[str] | None = None  # while a style block is being read
        self.whole = False
        self.unseen = 0

    def step(self) -> None:
        self.steps += 1
        if self.steps % 500 == 0 and time.monotonic() > self.until:
            raise ValueError("took too long to read")

    # --- The page's code

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.step()
        given = {name: value or "" for name, value in attrs}
        self.end_open(tag)
        above = self.stack[-1] if self.stack else OUTSIDE
        style, around = given.get("style", ""), above.around
        if self.rules.plain or self.rules.inside:
            names = names_of(tag, given)
            style = self.rules.on(names, around, style)
            around |= self.rules.outer.intersection(names)
        look = look_of(style) if style else PLAIN
        color = look.color or (color_of(given.get("color", "").lower()) if tag == "font" else None)
        dark = look.dark
        if dark is None and "bgcolor" in given:
            dark = color_of(given["bgcolor"].lower().strip()) == "other"
        bold = above.bold or tag in HEADINGS or tag in ("b", "strong", "u")
        sizeless = above.sizeless
        if look.size in ("none", "some"):
            sizeless = look.size == "none"
        element = Element(
            tag=tag,
            hidden=above.hidden
            or tag in NEVER_SHOWN
            or "hidden" in given
            or look.hidden
            or (above.closed and tag != "summary"),
            sizeless=sizeless,
            color=color or above.color,
            dark=above.dark if dark is None else dark,
            bold=bold if look.bold is None else look.bold,
            raised=above.raised or tag == "sup" or look.raised,
            line=look.line or above.line,
            around=around,
            closed=tag == "details" and "open" not in given,
        )
        if tag == "style":
            self.css = []
        if look.break_before:
            self.page_ends()
        if tag in BLOCKS:
            self.flush()
        for name in ("id", "name"):
            if (place := given.get(name, "")) and (name == "id" or tag == "a"):
                if ANCHOR.fullmatch(place):
                    self.waiting.append(place)
        if not element.hidden:
            self.show(tag, given)
        if tag not in EMPTY:
            if len(self.stack) >= MAX_DEPTH:
                raise ValueError("nested too deeply")
            self.stack.append(element)
            self.open[tag] += 1
        if look.break_after:
            self.page_ends()

    def show(self, tag: str, given: dict[str, str]) -> None:
        if tag == "br":
            self.newlines += 1
            self.draft.pieces.append(Piece("\n", True, False))
            if self.newlines > 1:
                self.flush()
        elif tag == "hr":
            self.flush()
            self.page_ends()
        elif tag == "table":
            if self.tables:
                self.tables[-1].holds_table = True
            if len(self.tables) >= MAX_TABLES_INSIDE:
                raise ValueError("too many tables inside each other")
            self.tables.append(Table())
        elif tag == "tr" and self.tables:
            self.tables[-1].new_row()
        elif tag in ("td", "th") and self.tables:
            self.tables[-1].new_cell(given.get("colspan", ""), given.get("rowspan", ""))
        elif tag == "a" and given.get("href", "").startswith("#"):
            self.link = given["href"][1:]

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # In HTML only the empty tags end themselves. "<div/>" and "<ix:nonfraction/>" come from
        # tools that write XHTML, where each does, and the SEC serves those the same way.
        self.handle_starttag(tag, attrs)
        if tag not in EMPTY:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        self.step()
        if tag in ("html", "body"):
            self.whole = True
        if tag == "style" and self.css is not None:
            self.rules.add("".join(self.css))
            self.css = None
        if not self.open[tag]:
            return
        if tag in INLINE:
            # A crossed-over inline end never closes the block around it.
            for place in range(len(self.stack) - 1, -1, -1):
                if self.stack[place].tag == tag:
                    del self.stack[place]
                    self.open[tag] -= 1
                    break
                if self.stack[place].tag in BLOCKS:
                    return
            if tag == "a":
                self.link = None
            return
        while self.stack:
            if self.close_one() == tag:
                break

    def end_open(self, tag: str) -> None:
        ends = ENDS.get(tag) or (ENDS["p"] if tag in BLOCKS else None)
        if not ends:
            return
        for place in range(len(self.stack) - 1, -1, -1):
            name = self.stack[place].tag
            if name in ends:
                while len(self.stack) > place:
                    self.close_one()
                if name == tag or tag not in ENDS:
                    return
            elif name in FENCES:
                return

    def close_one(self) -> str:
        element = self.stack[-1]
        if element.tag in BLOCKS:
            self.flush()
            if element.tag == "table" and not element.hidden and self.tables:
                self.end_table()
        self.stack.pop()
        self.open[element.tag] -= 1
        return element.tag

    def close_page(self) -> None:
        HTMLParser.close(self)
        while self.stack:
            self.close_one()
        while self.tables:
            self.end_table()
        self.flush()

    def handle_data(self, data: str) -> None:
        if self.css is not None:
            self.css.append(data)
        elif not self.stack or self.stack[-1].is_seen:
            self.add(data)
        elif not (self.stack[-1].hidden or self.stack[-1].closed):
            self.unseen += len(one_line(data))

    # --- Paragraphs

    def add(self, text: str) -> None:
        text = visible(text)
        if not text:
            return
        around = self.stack[-1] if self.stack else OUTSIDE
        if text.strip():
            self.newlines = 0
            if self.draft.line is None:
                self.draft.line = around.line
            self.draft.places += self.waiting
            self.waiting = []
            if self.link is not None:
                self.draft.links.append((len(self.draft.pieces), self.link))
        self.draft.pieces.append(Piece(text, around.bold, around.raised))

    def page_ends(self) -> None:
        if not self.tables:
            self.breaks.add(len(self.blocks))

    def flush(self) -> None:
        """Ends the paragraph."""
        draft, self.draft, self.newlines = self.draft, Draft(), 0
        if any(piece.raised for piece in draft.pieces):
            draft.pieces = lowered(draft.pieces)
        text = one_line("".join(piece.text for piece in draft.pieces))
        if not text:
            self.waiting = draft.places + self.waiting
            return
        self.made += 1
        if self.made > MAX_BLOCKS:
            raise ValueError("too many paragraphs")
        if draft.places:
            self.anchor = draft.places[-1]
        bold = 0
        for piece in draft.pieces:
            if not piece.bold and piece.text.strip():
                break
            bold += len(one_line(piece.text)) + 1
        is_heading = bold >= len(text) and len(text) <= HEADING_CHARS
        for place, to in draft.links:
            words = one_line(draft.pieces[place].text)
            self.links.append(Link(text, words, to, len(self.blocks)))
        block = Block(
            "heading" if is_heading else "text",
            *(text, self.anchor, tuple(draft.places), min(bold, len(text))),
        )
        if not self.goes_with_last_line(block, draft.line):
            self.put(block)

    def goes_with_last_line(self, block: Block, line: Line | None) -> bool:
        """Puts a printed line together with the one above it, when both are one paragraph."""
        if self.tables:
            return False
        last, self.last_line = self.last_line, line
        if line is None or last is None or not self.blocks:
            return False
        step = line.top - last.top
        if step < 0:
            self.page_ends()
            return False
        above = self.blocks[-1]
        if len(above.text) > MAX_PARAGRAPH:
            return False
        if above.kind != block.kind or step > 1.35 * last.height or STARTS_ANEW.match(block.text):
            return False
        text = f"{above.text} {block.text}"
        if above.kind == "heading" and len(text) > HEADING_CHARS:
            return False
        bold = len(text) if above.kind == "heading" else above.bold
        self.blocks[-1] = Block(above.kind, text, above.anchor, above.places + block.places, bold)
        return True

    def put(self, block: Block) -> None:
        if not (self.tables and self.tables[-1].put(block)):
            self.blocks.append(block)

    def end_table(self) -> None:
        table = self.tables.pop()
        if not self.tables:
            self.widen_links(table)
        for block in blocks_of(table):
            self.put(block)

    def widen_links(self, table: Table) -> None:
        """In a table, the words of a line are in the cells beside the link."""
        first = len(self.links)
        while first and self.links[first - 1].block == len(self.blocks):
            first -= 1
        if first == len(self.links):
            return
        whole: dict[str, str] = {}
        for row in table.rows:
            line = " ".join(cell.text for cell in row if cell.blocks)
            for cell in row:
                for block in cell.blocks:
                    whole.setdefault(block.text, line)
        self.links[first:] = [
            Link(whole.get(link.row, link.row), link.text, link.to, link.block)
            for link in self.links[first:]
        ]


# --- What is on every page of the paper, and not part of the text

LONE_NUMBER = re.compile(r"[-\u2013\u2014]?\s*(\d{1,3})\s*[-\u2013\u2014]?")
PAGE_NAME = re.compile(r"page\s*\d{1,3}|[A-Z]-\d{1,3}", re.I)
SMALL_ROMAN = re.compile(r"[ivxl]{1,6}")
ITEM_LINE = re.compile(r"(part [iv]+\W*)?items? ?\d", re.I)  # report_parts.py deals with these
SECTION_LINE = re.compile(r"(3\s?\.?\s?)?\(?d\s?[.):-]+\s*(certain )?risk factors\W*", re.I)
BACK = re.compile(r"\(?(back to |return to )?(the )?(table of contents|index|contents)\)?", re.I)
DASHED = re.compile(r"([-\u2013\u2014])\s*\d{1,3}\s*\1")
ONLY_A_LINE = re.compile(r"[-_=*.\s\u2013\u2014]{4,}")
LOOK_BACK = 4
STEPS = ((1, 1), (2, 1), (2, 2))
NEAR = 3  # blocks from the end of a page


def page_numbers(blocks: list[Block], edge: set[int], breaks: set[int]) -> set[int]:
    """Lone numbers that count the pages: they grow by one from page to page. Any other lone
    number may be a value of the company, and stays."""
    lone = [
        (place, int(found[1]))
        for place, block in enumerate(blocks)
        if block.kind != "table"
        and (not breaks or place in edge)
        and (found := LONE_NUMBER.fullmatch(block.text))
    ]
    if not breaks:
        # Nothing says where a page ends, so only a long count is one.
        near = [
            place
            for at, (place, value) in enumerate(lone)
            if any(value - other == 1 for _, other in lone[max(0, at - 1) : at])
            or any(other - value == 1 for _, other in lone[at + 1 : at + 2])
        ]
        return set(near) if len(near) >= 5 else set()
    ends = sorted(breaks)
    on_page = [(bisect_right(ends, place), value, place) for place, value in lone]
    seen = {(page, value) for page, value, _ in on_page}
    counted = {
        place
        for page, value, place in on_page
        # A page without a number, or a second sign for the same end, can stand between.
        if any((page + way * far, value + way * by) in seen for way in (1, -1) for far, by in STEPS)
    }
    # Where each line has a place of its own, one page can look like many. There, three in a row.
    counts = [1] * len(on_page)  # how long the count is that ends with this one
    before: dict[int, int] = {}
    for at, (page, value, _) in enumerate(on_page):
        for other in range(max(0, at - LOOK_BACK), at):
            if on_page[other][1] == value - 1 and on_page[other][0] < page:
                counts[at], before[at] = counts[other] + 1, other
    for at, count in enumerate(counts):
        step: int | None = at
        while count >= 3 and step is not None and on_page[step][2] not in counted:
            counted.add(on_page[step][2])
            step = before.get(step)
    dashed = {place for _, _, place in on_page if DASHED.fullmatch(blocks[place].text)}
    return counted | dashed


def without_furniture(
    blocks: list[Block], breaks: set[int], links: list[Link], least: int
) -> tuple[list[Block], list[Link], set[int]]:
    """Leaves out page numbers, and short lines that stand at the edge of many pages."""

    def shape(block: Block) -> str:
        """The same line on every page, whatever page number stands before or behind it."""
        if len(block.text) > 200:
            return block.text
        return re.sub(r"^\d{1,3}[\s|]+|[\s|]+(p(age|g)?\.?\s*)?\d{1,3}$", "", block.text.lower())

    def can_be(block: Block) -> bool:
        return (
            block.kind != "table"
            and len(block.text) <= (100 if shape(block) == block.text.lower() else 200)
            and not ITEM_LINE.match(block.text)
            and not re.search(r"[a-z]{3}[.;:]$", block.text)  # a sentence
        )

    edge = {
        place
        for at in breaks
        for place in range(max(0, at - NEAR), min(len(blocks), at + NEAR))
        if blocks[place].kind != "table"
    }
    often = Counter(shape(blocks[place]) for place in edge if can_be(blocks[place]))
    inside = Counter(
        shape(block)
        for place, block in enumerate(blocks)
        if place not in edge and can_be(block) and shape(block) in often
    )
    gone = page_numbers(blocks, edge, breaks) | {
        place
        for place, block in enumerate(blocks)
        if block.kind != "table"
        and (
            PAGE_NAME.fullmatch(block.text)
            or ONLY_A_LINE.fullmatch(block.text)
            or BACK.fullmatch(block.text)
            or (place in edge and SMALL_ROMAN.fullmatch(block.text))
            or (
                place in edge
                and can_be(block)
                and often[shape(block)] >= least
                and inside[shape(block)] * 3 <= often[shape(block)]
            )
        )
    }
    # Form 20-F: the section's own heading, and the same line again on each of its pages.
    named = [at for at, one in enumerate(blocks) if SECTION_LINE.fullmatch(one.text)]
    if not any(at not in gone and blocks[at].kind == "heading" for at in named):
        gone -= set([at for at in named if at in gone][:1])
    kept: list[Block] = []
    now_at: list[int] = []
    places: tuple[str, ...] = ()
    after_break = False
    for at, block in enumerate(blocks):
        after_break = after_break or at in breaks
        now_at.append(len(kept))
        if at in gone:
            places += block.places  # a link may point at the line above the text
            continue
        if after_break and kept and goes_on(kept[-1], block):
            last = kept[-1]
            kept[-1] = Block(
                "text",
                *(f"{last.text} {block.text}", last.anchor),
                *(last.places + places + block.places, last.bold),
            )
            now_at[-1] = len(kept) - 1
        else:
            kept.append(
                Block(block.kind, block.text, block.anchor, places + block.places, block.bold)
            )
        places, after_break = (), False
    now_at.append(len(kept))
    moved = [Link(link.row, link.text, link.to, now_at[link.block]) for link in links]
    return kept, moved, {now_at[at] for at in breaks}


def with_marks(blocks: list[Block]) -> tuple[list[Block], list[int]]:
    """A bullet or a letter that stands alone belongs to the text after it. Also gives where each
    block is now."""
    kept: list[Block] = []
    now_at: list[int] = []
    mark: Block | None = None
    for block in blocks:
        now_at.append(len(kept))
        if mark and block.kind != "table":
            text, places = f"{mark.text} {block.text}", mark.places + block.places
            bold = len(text) if block.kind == "heading" else 0
            block = Block(block.kind, text, block.anchor, places, bold)
        elif mark:
            kept.append(mark)
            now_at[-1] = len(kept)
        mark = None
        if is_mark([block]):
            mark = block
        else:
            kept.append(block)
    if mark:
        kept.append(mark)
    return kept, [*now_at, len(kept)]


def goes_on(before: Block, after: Block) -> bool:
    """A paragraph that the end of a page cut in two."""
    return (
        before.kind == after.kind == "text"
        and len(before.text) <= MAX_PARAGRAPH
        and not re.search(r"[.!?:;][\"'”’)]*$", before.text)
        and bool(re.match(r"[a-z(]", after.text))
    )


def decoded(body: bytes) -> str:
    """Nearly all pages are UTF-8. One broken sign in such a page must not garble the others."""
    text = body.decode("utf-8", errors="replace")
    broken = text.count("\ufffd")
    if broken and broken * 2 > sum(1 for sign in text if ord(sign) > 127):
        return body.decode("cp1252", errors="replace")
    return text


def page_of(body: bytes, seconds: float = 60, least_repeats: int = 5) -> Page:
    """Raises ValueError for a page that cannot be read, or not within the time."""
    reader = Reader(seconds)
    reader.feed(decoded(body))
    reader.close_page()
    blocks, links, breaks = without_furniture(
        *(reader.blocks, reader.breaks, reader.links, least_repeats)
    )
    blocks, now_at = with_marks(blocks)
    links = [Link(link.row, link.text, link.to, now_at[link.block]) for link in links]
    ends = frozenset(now_at[at] for at in breaks)
    return Page(tuple(blocks), tuple(links), ends, reader.whole, reader.unseen)
