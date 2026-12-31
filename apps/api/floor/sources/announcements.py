"""What the floor needs to know from a company's announcements, whoever publishes them.

An announcement is what a company files between its reports: results, new managers, deals. It has
a main page and often a press release beside it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal, Protocol

from floor.sources.company_reports import Passage

# format: a PDF, a picture or another file that is no page. large: more than we take in.
# no_text: a page of pictures, or an empty one. broken: a page that cannot be read.
WhyNot = Literal["format", "large", "no_text", "broken"]


@dataclass(frozen=True)
class Filing:
    number: str  # the source's own number for it
    form: str
    filed_on: date
    items: tuple[str, ...]  # what the form says it is about, such as "2.02"; empty: not stated
    url: str  # the main page


@dataclass(frozen=True)
class Document:
    """The main page of an announcement, or one of its press releases."""

    kind: str  # as the source calls it: "8-K", "EX-99.1"
    description: str  # the company's own, often empty
    url: str
    why_not: WhyNot | None  # empty: its text was read
    title: str = ""  # its first real heading; empty: none was found
    pictures: int = 0  # on the page, and not read
    in_pictures: bool = False  # most of its words are, so what was read is the lesser part
    passages: tuple[Passage, ...] = ()  # numbered through the whole announcement


class Announcements(Protocol):
    source: str

    def listed(self, sec_id: int, since: date) -> tuple[Filing, ...]:
        """All from this day on, newest first, or SourceError."""
        ...

    def text(self, sec_id: int, filing: Filing) -> tuple[Document, ...]:
        """The main page first. All of them, or SourceError: never a part."""
        ...
