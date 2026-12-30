"""Turns the page of a report into blocks of plain text, as a reader of the page sees them.

Pure: no network, no database. A block is a heading, a paragraph or a table. What the page hides
is left out: only what a person can see may count as the company's words. Nothing of the page's
own code is kept, except the names of its places (anchors), and those only when they are plain.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Literal

Kind = Literal["heading", "text", "table"]

BLOCKS = frozenset(
    "address article aside blockquote body center dd div dl dt fieldset footer form h1 h2 h3 h4 h5 "
    "h6 header html li main nav ol p pre section table tbody td tfoot th thead tr ul".split()
)
HEADINGS = frozenset("h1 h2 h3 h4 h5 h6".split())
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
HIDDEN_STYLE = re.compile(
    r"display:none|visibility:(hidden|collapse)"
    r"|opacity:0*(\.0+)?(;|!|$)|(left|top|text-indent|margin-left|margin-top):-\d{4,}"
    r"|(^|;)(max-)?(height|width):0(px|pt)?(;|!|$).*overflow:hidden"
    r"|overflow:hidden.*;(max-)?(height|width):0(px|pt)?(;|!|$)"
)
# Text without a size cannot be seen, but what is inside may have a size of its own.
FONT_SIZE = re.compile(r"font-size:(\d{0,5}(?:\.\d{1,9})?)(px|pt|em|rem|%)?(?:;|!|$)")
WHITE = re.compile(r"(^|;)color:(#fff|#ffffff|white|rgb\(255,255,255\))(;|!|$)")
BACKGROUND = re.compile(
    r"(^|;)background(-color)?:(?!(#fff|#ffffff|white|transparent|none)(;|!|$))"
)
BOLD = re.compile(r"font-weight:(bold|bolder|[6-9]00)|(^|;)font:[^;]*\bbold")
NOT_BOLD = re.compile(r"font-weight:(normal|lighter|[1-5]00)")
TOP = re.compile(r"(?:^|;)top:(-?\d{1,5}(?:\.\d{1,6})?)(?:pt|px)")
LINE_HEIGHT = re.compile(r"line-height:(\d{1,4}(?:\.\d{1,6})?)(?:pt|px)")
PAGE_BREAK = re.compile(r"(page-)?break-(before|after):(always|page|left|right)")
CLASS_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")

# A printed line that begins like this is never the rest of the line above.
STARTS_ANEW = re.compile(
    r"[\u2022\u25cf\u25aa\u2013\u2014]|\(?\w{1,2}[).] |(part [iv]+\W*)?items? ?\d", re.I
)

LONG_CELL = 300  # a table with so much text in one cell only lays out the page
HEADING_CHARS = 250
MAX_DEPTH = 2000  # deeper than any real page, and a stop for a page made to waste time


@dataclass(frozen=True)
class Block:
    kind: Kind
    text: str  # a table has a line for each row, and " | " between its cells
    anchor: str = ""  # the nearest named place at or before it
    places: tuple[str, ...] = ()  # the named places that point right at it
    bold: int = 0  # so many signs at its start are bold or underlined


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
    whole: bool  # it has its end


@dataclass(frozen=True)
class Line:
    """Some reports are pages of single lines, each with its place on the paper."""

    top: float
    height: float


@dataclass
class Element:
    tag: str
    hidden: bool
    sizeless: bool
    bold: bool
    line: Line | None  # where on the page it stands, if each printed line has a place
    dark: bool  # it, or what is around it, has a background: white text on it can be seen


@dataclass
class Draft:
    """One paragraph while it is being read."""

    parts: list[str] = field(default_factory=list)
    bold: list[bool] = field(default_factory=list)
    places: list[str] = field(default_factory=list)
    links: list[tuple[int, str]] = field(default_factory=list)  # which part, and to where
    line: Line | None = None


@dataclass
class Table:
    rows: list[list[list[Block]]] = field(default_factory=list)
    holds_table: bool = False


def line_of(style: str) -> Line | None:
    if "position:" not in style or not (top := TOP.search(style)):
        return None
    height = LINE_HEIGHT.search(style)
    return Line(float(top[1]), float(height[1]) if height else 12)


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


class Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[Element] = []
        self.blocks: list[Block] = []
        self.links: list[Link] = []
        self.breaks: set[int] = set()  # a page of the paper ends before these blocks
        self.draft = Draft()
        self.tables: list[Table] = []
        self.anchor = ""
        self.last_line: Line | None = None  # of the last block, if it has one
        self.waiting: list[str] = []  # named places before any text
        self.newlines = 0
        self.link: str | None = None
        self.hiding: set[str] = set()  # classes that the page's own style hides
        self.in_style = False
        self.whole = False

    # --- The page's code

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        given = {name: value or "" for name, value in attrs}
        self.end_open(tag)
        above = self.stack[-1] if self.stack else Element("", False, False, False, None, False)
        style = re.sub(r"\s+", "", given.get("style", "").lower())
        hidden = (
            above.hidden
            or tag in NEVER_SHOWN
            or "hidden" in given
            or bool(style and HIDDEN_STYLE.search(style))
            or bool(self.hiding and self.hiding & set(given.get("class", "").lower().split()))
        )
        dark = above.dark or "bgcolor" in given or bool(style and BACKGROUND.search(style))
        color = given.get("color", "").lower() if tag == "font" else ""
        if not dark and (color in ("white", "#ffffff") or (style and WHITE.search(style))):
            hidden = True
        sizeless = above.sizeless
        if style and (size := FONT_SIZE.search(style)) and size[1]:
            is_relative = size[2] in ("em", "%")
            sizeless = float(size[1]) == 0 or (above.sizeless and is_relative)
        bold = above.bold or tag in HEADINGS or tag in ("b", "strong", "u")
        if style and NOT_BOLD.search(style):
            bold = False
        elif style and (BOLD.search(style) or "underline" in style):
            bold = True
        if tag == "style":
            self.in_style = True
        if style and (found := PAGE_BREAK.search(style)) and found[2] == "before":
            self.page_ends()
        if tag in BLOCKS:
            self.flush()
        for name in ("id", "name"):
            if (place := given.get(name, "")) and (name == "id" or tag == "a"):
                if ANCHOR.fullmatch(place):
                    self.waiting.append(place)
        if not hidden:
            if tag == "br":
                self.newlines += 1
                self.add("\n")
                if self.newlines > 1:
                    self.flush()
            elif tag == "hr":
                self.flush()
                self.page_ends()
            elif tag == "table":
                if self.tables:
                    self.tables[-1].holds_table = True
                self.tables.append(Table())
            elif tag == "tr" and self.tables:
                self.tables[-1].rows.append([])
            elif tag in ("td", "th") and self.tables:
                if not self.tables[-1].rows:
                    self.tables[-1].rows.append([])
                self.tables[-1].rows[-1].append([])
            elif tag == "a" and given.get("href", "").startswith("#"):
                self.link = given["href"][1:]
        if tag not in EMPTY:
            if len(self.stack) >= MAX_DEPTH:
                raise ValueError("nested too deeply")
            self.stack.append(
                Element(tag, hidden, sizeless, bold, line_of(style) or above.line, dark)
            )
        if style and found and found[2] == "after":
            self.page_ends()

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # In HTML only the empty tags end themselves. "<div/>" and "<ix:nonfraction/>" come from
        # tools that write XHTML, where each does, and the SEC serves those the same way.
        self.handle_starttag(tag, attrs)
        if tag not in EMPTY:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("html", "body"):
            self.whole = True
        if tag == "style":
            self.in_style = False
        if not any(element.tag == tag for element in reversed(self.stack)):
            return
        if tag in ("span", "font", "b", "i", "u", "a", "strong", "em"):
            # A crossed-over inline end never closes the block around it.
            for place in range(len(self.stack) - 1, -1, -1):
                if self.stack[place].tag == tag:
                    del self.stack[place]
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
        return element.tag

    def close_page(self) -> None:
        HTMLParser.close(self)
        while self.stack:
            self.close_one()
        self.flush()

    def handle_data(self, data: str) -> None:
        if self.in_style:
            for names, rule in CLASS_RULE.findall(data[:200_000]):
                if HIDDEN_STYLE.search(re.sub(r"\s+", "", rule.lower())):
                    self.hiding |= {name.lower() for name in re.findall(r"\.([\w-]+)", names)}
        elif not (self.stack and (self.stack[-1].hidden or self.stack[-1].sizeless)):
            self.add(data)

    # --- Paragraphs

    def add(self, text: str) -> None:
        text = visible(text)
        if not text:
            return
        if text.strip():
            self.newlines = 0
            if not self.draft.parts and self.stack:
                self.draft.line = self.stack[-1].line
            self.draft.places += self.waiting
            self.waiting = []
        if self.link is not None and text.strip():
            self.draft.links.append((len(self.draft.parts), self.link))
        self.draft.parts.append(text)
        self.draft.bold.append(bool(self.stack and self.stack[-1].bold))

    def page_ends(self) -> None:
        if not self.tables:
            self.breaks.add(len(self.blocks))

    def flush(self) -> None:
        """Ends the paragraph."""
        draft, self.draft, self.newlines = self.draft, Draft(), 0
        text = one_line("".join(draft.parts))
        if not text:
            self.waiting = draft.places + self.waiting
            return
        if draft.places:
            self.anchor = draft.places[-1]
        bold = 0
        for part, is_bold in zip(draft.parts, draft.bold, strict=True):
            if not is_bold and part.strip():
                break
            bold += len(one_line(part)) + 1
        is_heading = bold >= len(text) and len(text) <= HEADING_CHARS
        for place, to in draft.links:
            self.links.append(Link(text, one_line(draft.parts[place]), to, len(self.blocks)))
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
        if above.kind != block.kind or step > 1.35 * last.height or STARTS_ANEW.match(block.text):
            return False
        text = f"{above.text} {block.text}"
        if above.kind == "heading" and len(text) > HEADING_CHARS:
            return False
        bold = len(text) if above.kind == "heading" else above.bold
        self.blocks[-1] = Block(above.kind, text, above.anchor, above.places + block.places, bold)
        return True

    def put(self, block: Block) -> None:
        if self.tables and self.tables[-1].rows and self.tables[-1].rows[-1]:
            self.tables[-1].rows[-1][-1].append(block)
        else:
            self.blocks.append(block)

    # --- Tables

    def end_table(self) -> None:
        table = self.tables.pop()
        rows = [[cell for cell in row if cell] for row in table.rows]
        rows = [row for row in rows if row]
        if not rows:
            return
        first = len(self.links)
        while first and self.links[first - 1].block == len(self.blocks) and not self.tables:
            first -= 1
        self.widen_links(rows, first)
        lays_out = (
            table.holds_table
            or len(rows) == 1
            or all(len(row) == 1 for row in rows)
            or all(is_mark(row[0]) for row in rows)
            or any(len(block.text) > LONG_CELL for row in rows for cell in row for block in cell)
        )
        if lays_out:
            self.put_laid_out(rows)
        else:
            self.put_table(rows)

    def put_laid_out(self, rows: list[list[list[Block]]]) -> None:
        """Even in a table that lays out the page, some lines can be those of a real one."""
        real: list[list[list[Block]]] = []
        for row in [*rows, []]:
            if is_real(row):
                real.append(row)
                continue
            if real:
                self.put_table(real)
                real = []
            for block in laid_out(row):
                self.put(block)

    def put_table(self, rows: list[list[list[Block]]]) -> None:
        lines = [
            joined_cells([" ".join(block.text for block in cell) for cell in row]) for row in rows
        ]
        blocks = [block for row in rows for cell in row for block in cell]
        places = tuple(place for block in blocks for place in block.places)
        self.put(Block("table", "\n".join(lines), blocks[0].anchor, places))

    def widen_links(self, rows: list[list[list[Block]]], first: int) -> None:
        """In a table, the words of a line are in the cells beside the link."""
        whole: dict[str, str] = {}
        for row in rows:
            line = " ".join(block.text for cell in row for block in cell)
            for cell in row:
                for block in cell:
                    whole.setdefault(block.text, line)
        self.links[first:] = [
            Link(whole.get(link.row, link.row), link.text, link.to, link.block)
            for link in self.links[first:]
        ]


def is_mark(cell: list[Block]) -> bool:
    """A bullet, or a number such as (1) or a)."""
    return len(cell) == 1 and bool(
        re.fullmatch(r"[^\w\s$€£¥%]{1,2}|o|\(?(\d{1,2}|[A-Za-z]|[ivx]{1,4})[).]", cell[0].text)
    )


def is_real(row: list[list[Block]]) -> bool:
    return (
        len(row) >= 3
        and not is_mark(row[0])
        and all(one.kind != "table" and len(one.text) <= LONG_CELL for cell in row for one in cell)
    )


def laid_out(row: list[list[Block]]) -> list[Block]:
    """A line of a table that is only layout: one paragraph, unless a cell has several."""
    if not row:
        return []
    blocks = [block for cell in row for block in cell]
    if len(blocks) == 1:
        return blocks
    together = is_mark(row[0]) or all(len(cell) == 1 for cell in row)
    if not together:
        return blocks
    head, rest = blocks[: len(row[0]) + 1], blocks[len(row[0]) + 1 :]
    if not is_mark(row[0]):
        head, rest = blocks, []
    text = " ".join(block.text for block in head)
    bold = 0
    for block in head:
        bold += block.bold + 1
        if block.bold < len(block.text):
            break
    is_heading = bold >= len(text) and len(text) <= HEADING_CHARS
    places = tuple(place for block in head for place in block.places)
    anchor = head[-1].anchor
    kind: Kind = "heading" if is_heading else "text"
    return [Block(kind, text, anchor, places, min(bold, len(text))), *rest]


def joined_cells(cells: list[str]) -> str:
    """ "$" and "%" often have cells of their own, and so has the end of a bracket."""
    line = ""
    glue = True
    for cell in cells:
        if not cell:
            continue
        if line and not glue and not re.fullmatch(r"[)%]+|\)?\s*(pts?|bps)\.?", cell):
            line += " | "
        line += cell
        glue = bool(re.fullmatch(r"\(?[$€£¥₪]\s*\(?", cell))
    return line


# --- What is on every page of the paper, and not part of the text

PAGE_NUMBER = re.compile(r"(page\s*)?[-–—]?\s*([A-Z]-?)?(\d{1,3}|[ivxl]{1,6})\s*[-–—]?", re.I)
ITEM_LINE = re.compile(r"(part [iv]+\W*)?items? ?\d", re.I)  # report_parts.py deals with these
BACK = re.compile(r"\(?(back to |return to )?(the )?(table of contents|index|contents)\)?", re.I)


def without_furniture(
    blocks: list[Block], breaks: set[int], links: list[Link], least: int
) -> tuple[list[Block], list[Link]]:
    """Leaves out page numbers, and short lines that stand at the edge of many pages."""

    def shape(block: Block) -> str:
        """The same line on every page, whatever page number stands before or behind it."""
        return re.sub(r"^\W*\d{1,3}\b|\b\d{1,3}\W*$", "", block.text.lower()).strip()

    edge = {
        place
        for at in breaks
        for place in range(max(0, at - 3), min(len(blocks), at + 3))
        if blocks[place].kind != "table"
        and len(blocks[place].text) <= 100
        and not ITEM_LINE.match(blocks[place].text)
    }
    often = Counter(shape(blocks[place]) for place in edge)
    gone = {
        place
        for place, block in enumerate(blocks)
        if block.kind != "table"
        and (
            PAGE_NUMBER.fullmatch(block.text)
            or BACK.fullmatch(block.text)
            or (place in edge and often[shape(block)] >= least)
        )
    }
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
    return kept, moved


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
        and not re.search(r"[.!?:;][\"'”’)]*$", before.text)
        and bool(re.match(r"[a-z(]", after.text))
    )


def page_of(body: bytes, least_repeats: int = 5) -> Page:
    """Raises ValueError for a page that cannot be read."""
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        text = body.decode("cp1252", errors="replace")
    reader = Reader()
    reader.feed(text)
    reader.close_page()
    blocks, links = without_furniture(reader.blocks, reader.breaks, reader.links, least_repeats)
    blocks, now_at = with_marks(blocks)
    links = [Link(link.row, link.text, link.to, now_at[link.block]) for link in links]
    return Page(tuple(blocks), tuple(links), reader.whole)
