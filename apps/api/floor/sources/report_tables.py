"""Blocks of text, and the tables of a report's page turned into them. Pure.

A table keeps its lines and its columns: an empty place stays empty, so that no value moves under
the name of another column. Many tables only lay out the page. Those become paragraphs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

Kind = Literal["heading", "text", "table"]

LONG_CELL = 300  # so much text in a cell is a paragraph, not a value
HEADING_CHARS = 250
WIDEST = 1000  # columns


@dataclass(frozen=True)
class Block:
    kind: Kind
    text: str  # a table has a line for each row, and " | " between its columns
    anchor: str = ""  # the nearest named place at or before it
    places: tuple[str, ...] = ()  # the named places that point right at it
    bold: int = 0  # so many signs at its start are bold or underlined


@dataclass
class Cell:
    start: int  # its columns, as the page counts them
    end: int
    blocks: list[Block] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(block.text for block in self.blocks)

    @property
    def is_long(self) -> bool:
        return any(len(block.text) > LONG_CELL for block in self.blocks)


type Row = list[Cell]


class Table:
    def __init__(self) -> None:
        self.rows: list[Row] = []
        self.holds_table = False
        self.column = 0
        self.taken: dict[int, int] = {}  # columns that a cell from above still fills, and how long

    def new_row(self) -> None:
        self.rows.append([])
        self.column = 0
        self.taken = {column: rows - 1 for column, rows in self.taken.items() if rows > 1}

    def new_cell(self, wide: str, high: str) -> None:
        if not self.rows:
            self.new_row()
        while self.column in self.taken:
            self.column += 1
        end = min(self.column + count(wide), WIDEST)
        start = min(self.column, end - 1)
        self.rows[-1].append(Cell(start, end))
        self.column = end
        if (rows := count(high)) > 1:
            self.taken |= {column: rows for column in range(start, end)}

    def put(self, block: Block) -> bool:
        """False when no cell is open."""
        if not self.rows or not self.rows[-1]:
            return False
        self.rows[-1][-1].blocks.append(block)
        return True


def count(text: str) -> int:
    return max(1, min(int(text), WIDEST)) if re.fullmatch(r"\d{1,4}", text) else 1


def blocks_of(table: Table) -> list[Block]:
    rows = [[cell for cell in row if cell.blocks] for row in table.rows]
    rows = [row for row in rows if row]
    if not rows:
        return []
    is_wide = any(len(row) >= 3 and not is_mark(row[0].blocks) for row in rows)
    lays_out = (
        table.holds_table
        or all(len(row) == 1 for row in rows)
        or all(is_mark(row[0].blocks) for row in rows)
        or (len(rows) == 1 and sum(bool(VALUE.fullmatch(cell.text)) for cell in rows[0]) < 2)
    )
    has_long = any(cell.is_long for row in rows for cell in row)
    figures = figures_of(rows)
    columns = columns_of([glued(row, figures) for row in rows if not lays_out])
    found: list[Block] = []
    real: list[Row] = []
    for row in [*rows, []]:
        if row and not lays_out and (not has_long or is_real(row, is_wide)):
            real.append(row)
            continue
        if real:
            found.append(as_table(real, columns, figures))
            real = []
        found += laid_out(row)
    return found


VALUE = re.compile(r"\(?[$€£¥₪]?\s*\(?\d[\d,.]*\s*\)?\s*%?\)?|[-\u2013\u2014]")


def is_mark(cell: list[Block]) -> bool:
    """A bullet, or a number such as (1) or a)."""
    return len(cell) == 1 and bool(
        re.fullmatch(r"[^\w\s$€£¥₪%]{1,2}|o|\(?(\d{1,2}|[A-Za-z]|[ivx]{1,4})[).]", cell[0].text)
    )


def is_real(row: Row, is_wide: bool) -> bool:
    """In a table with paragraphs in it: is this a line of values?"""
    if is_mark(row[0].blocks) and len(row) < 3:
        return False
    long = sum(cell.is_long for cell in row)
    return (len(row) >= 3 and long <= 1) or (is_wide and long == 0)


def laid_out(row: Row) -> list[Block]:
    """A line of a table that is only layout: one paragraph, unless a cell has several."""
    blocks = [block for cell in row for block in cell.blocks]
    if len(blocks) <= 1:
        return blocks
    if is_mark(row[0].blocks):
        return [joined(blocks[:2]), *blocks[2:]] if blocks[1].kind != "table" else blocks
    if all(len(cell.blocks) == 1 and cell.blocks[0].kind != "table" for cell in row):
        return [joined(blocks)]
    return blocks


def joined(blocks: list[Block]) -> Block:
    text = " ".join(block.text for block in blocks)
    bold = 0
    for block in blocks:
        bold += block.bold + 1
        if block.bold < len(block.text):
            break
    is_heading = bold >= len(text) and len(text) <= HEADING_CHARS
    places = tuple(place for block in blocks for place in block.places)
    kind: Kind = "heading" if is_heading else "text"
    return Block(kind, text, blocks[-1].anchor, places, min(bold, len(text)))


# --- Columns


@dataclass(frozen=True)
class Value:
    start: int
    end: int
    text: str
    is_whole: bool = False  # made of several cells, which so are one column


SIGN = re.compile(r"\(?[$€£¥₪]\s*\(?|\(")
UNIT = re.compile(r"[)%]+|\)?\s*(pts?|bps)\.?")
YEAR = re.compile(r"(19|20)\d\d\W*(\[\w+\])?")
# A title with a number in it, such as "July 27" or "Shares [1]", is no figure.
FIGURE = re.compile(
    r"([A-Z]{1,3}(?=\s*[$€£¥₪(]|\s+\d))?[^\w\[]*(\d[^A-Za-z\[]*(x|pts?\.?|bps\.?)?|[-\u2013\u2014])"
    r"[^\w\[]*(\[\w+\]\W*)*"
)


def is_figure(text: str) -> bool:
    return len(text) < 60 and bool(FIGURE.fullmatch(text)) and not YEAR.fullmatch(text)


def figures_of(rows: list[Row]) -> frozenset[tuple[int, int]]:
    """Where any line of the table has a figure."""
    return frozenset((one.start, one.end) for row in rows for one in row if is_figure(one.text))


def glued(row: Row, figures: frozenset[tuple[int, int]]) -> list[Value]:
    """ "$" and "%" often have cells of their own, and so has the end of a bracket. Where another
    line has a figure between a sign and the next cell, this line's figure is missing, and what
    comes next belongs to another column."""
    found: list[Value] = []
    opens = False
    for cell in row:
        text = cell.text
        last = found[-1] if found else None
        if last and opens:
            # Signs beside each other are titles.
            belongs = not re.match(r"\(?[$€£¥₪]", text) and not UNIT.fullmatch(text)
        else:
            # In a line of titles, "%" is the title of a column.
            belongs = bool(last and UNIT.fullmatch(text) and is_figure(last.text))
        if last and belongs and cell.start > last.end:
            belongs = not any(last.end <= start and end <= cell.start for start, end in figures)
        if last and belongs:
            whole = last.text + text
            found[-1] = Value(last.start, cell.end, whole, last.is_whole or is_figure(whole))
        else:
            found.append(Value(cell.start, cell.end, text))
        opens = bool(SIGN.fullmatch(text))
    return found


def columns_of(rows: list[list[Value]]) -> list[tuple[int, int]]:
    """The columns a reader sees, from left to right. The page counts many more of them. A name
    that stands over several columns makes none of its own, and nor does such a figure."""
    columns: list[tuple[int, int]] = []
    lines = [
        [one for one in row if is_figure(one.text) or YEAR.fullmatch(one.text)] for row in rows
    ]

    def is_one(start: int, end: int) -> bool:
        return all(sum(start <= one.start and one.end <= end for one in line) < 2 for line in lines)

    whole = {(one.start, one.end) for row in rows for one in row if one.is_whole}
    whole = {one for one in whole if is_one(*one)}
    places = {(one.start, one.end) for row in rows for one in row}
    widths = sorted((one not in whole, one[1] - one[0], *one) for one in places)
    for _, _, start, end in widths:
        under = [one for one in columns if one[0] < end and start < one[1]]
        if len(under) > 1:
            continue
        for one in under:
            columns.remove(one)
            start, end = min(start, one[0]), max(end, one[1])
        columns.append((start, end))
    return sorted(columns)


def as_table(
    rows: list[Row], columns: list[tuple[int, int]], figures: frozenset[tuple[int, int]]
) -> Block:
    lines = []
    for row in rows:
        places = [""] * len(columns)
        for value in glued(row, figures):
            at = next(at for at, one in enumerate(columns) if value.start < one[1])
            places[at] = f"{places[at]} {value.text}".strip()
        while len(places) > 1 and not places[-1]:
            places.pop()
        lines.append(" | ".join(places))
    blocks = [block for row in rows for cell in row for block in cell.blocks]
    return Block(
        "table",
        *("\n".join(lines), blocks[0].anchor),
        tuple(place for block in blocks for place in block.places),
    )
