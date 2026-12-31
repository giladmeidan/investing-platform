"""What is looked up for a question, in what the app already stores. Code does it, not a model.

By words, with PostgreSQL's own search for English. A word that few passages have counts for more
than one that stands everywhere.
"""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Literal

from sqlalchemy import Select, case, func, literal_column, null, or_, select, tuple_
from sqlalchemy.orm import Session

from floor.agents.ask.shapes import Understood
from floor.agents.checks import TO_A_MACHINE
from floor.agents.material import LEADS_TO, YEARS, figures_of, texts_of, used
from floor.agents.models import CompanyFile, FileSentence
from floor.agents.numbers import Place, moments_in, spans_in, years_alone
from floor.agents.prompts import named
from floor.agents.shapes import Figure
from floor.companies.models import (
    Announcement,
    AnnouncementPassage,
    Company,
    ReportPart,
    ReportPassage,
)
from floor.companies.page import page_of
from floor.core.settings import Settings
from floor.sources.company_reports import PartName

PARTS: dict[PartName, str] = {
    "business": "the description of the business",
    "risks": "the risk factors",
    "management": "management's discussion",
}

# A report's passage or an announcement's: which of them, its id, and the passage's number.
type Key = tuple[Literal["report", "announcement"], int, int]

ENGLISH: Any = literal_column("'english'::regconfig")
# PostgreSQL refuses to take apart a text with too many different words. No passage needs more.
MOST_CHARACTERS = 200_000
BEST_OF_EACH = 3  # so many passages of each search come before all others
UNDER_A_HEADING = 2  # so many passages below a heading that matches count half of it
OF_THE_NEWEST = 5  # so many first passages of a new announcement say what it is about
FEW_COMPANIES = 2  # up to so many get all years of figures
# A form 6-K does not say what it is about, so its title or first words must: "third quarter 2026
# results", and not the day on which they will come.
RESULTS = re.compile(
    r"\b(?:quarter|half[- ]year|full[- ]year|year)\b.*\bresults\b"
    r"|\bresults\b.*\b(?:quarter|half[- ]year|full[- ]year|year)\b",
    re.IGNORECASE | re.DOTALL,
)
TO_COME = re.compile(
    r"\b(?:to|will) (?:report|announce|release|publish|issue|host|hold|discuss)\b", re.IGNORECASE
)
# The main page of a form 8-K begins with its cover. What it announces stands under its items.
ITEM = re.compile(r"\s*Item\s+\d+\.\d+", re.IGNORECASE)
COVER = 80  # no cover has more passages
OPEN_PARTS = ("changes", "earning", "risks")  # of a company's file: they hold both sides


@dataclass(frozen=True)
class Found:
    """A passage, by the name the models know it by, such as "P3"."""

    company: str  # its ticker
    key: Key
    origin: str  # the report or announcement, in words
    under: str  # the heading it stands under
    kind: str
    place: Place


@dataclass
class Material:
    names: dict[str, str]  # of the companies, by ticker
    passages: dict[str, Found] = field(default_factory=dict)
    figures: dict[str, Figure] = field(default_factory=dict)
    figure_of: dict[str, str] = field(default_factory=dict)  # whose figure it is
    searched: list[str] = field(default_factory=list)  # in words
    empty: list[str] = field(default_factory=list)  # companies of which nothing is stored
    unread: list[str] = field(default_factory=list)  # what fits the question and had no room
    starts: list[str] = field(default_factory=list)  # how far back "what is new" was read
    withheld: int = 0


@dataclass(frozen=True)
class Row:
    """A passage without its text."""

    key: Key
    group: int  # the part or page it stands in
    kind: str
    length: int


def material_for(
    session: Session,
    companies: Sequence[Company],
    asked: Understood,
    settings: Settings,
    today: date,
) -> Material:
    material = Material({one.ticker: one.name for one in companies})
    share = settings.ask_characters // max(1, len(companies))
    for company in companies:
        shelf = Shelf(session, company, settings, today)
        found, withheld, no_room = shelf.look(asked, share)
        for one in found:
            material.passages[f"P{len(material.passages) + 1}"] = one
        material.withheld += withheld
        searched = list(shelf.origins)
        figures: dict[str, Figure] = {}
        if asked.figures or asked.advice:
            years = settings.years_shown if len(companies) <= FEW_COMPANIES else YEARS
            figures = figures_of(page_of(session, company, settings), years)
            for figure in figures.values():
                name = f"F{len(material.figures) + 1}"
                material.figures[name] = figure
                material.figure_of[name] = company.ticker
            searched += ["the figures of its accounts"] if figures else []
        material.searched.append(f"{company.name}: {', '.join(searched) or 'nothing is stored'}")
        if searched and not found and not figures:
            material.searched[-1] += ". Nothing in it fits the question"
        if not searched:
            material.empty.append(f"{company.name}. No text of its reports is stored yet.")
        if shelf.start:
            material.starts.append(f"{company.name}: {shelf.start}")
        if no_room:
            count = "1 passage" if no_room == 1 else f"{no_room} passages"
            material.unread.append(
                f"{company.name}: {count} with words of the question had no room and "
                f"{'was' if no_room == 1 else 'were'} not read"
            )
    material.searched += [*material.starts, *material.unread]
    return material


class Shelf:
    """What is stored of one company."""

    def __init__(self, session: Session, company: Company, settings: Settings, today: date) -> None:
        self._session, self._company = session, company
        texts = [used(session, one) for one in texts_of(session, company)]
        self._reports = {one.text_id: named(one) for one in texts}
        news = session.scalars(
            select(Announcement)
            .where(
                Announcement.company_id == company.id,
                Announcement.sec_id == company.sec_id,
                Announcement.text_read_at.is_not(None),
                Announcement.filed_on >= today - timedelta(days=settings.announcement_days),
            )
            .order_by(Announcement.filed_on.desc(), Announcement.number.desc())
        ).all()
        self._news = {one.id: one for one in news}
        self._newest = settings.ask_newest
        self.start = ""  # which announcements were read from their start, in words
        self.origins = [
            f"its {named(one)}"
            + "".join(f", in which {PARTS[part]} could not be found" for part in one.missing)
            for one in texts
        ]
        if news:
            count = "1 announcement" if len(news) == 1 else f"{len(news)} announcements"
            self.origins.append(f"{count} filed since {news[-1].filed_on:%-d %B %Y}")

    def look(self, asked: Understood, most: int) -> tuple[list[Found], int, int]:
        """The passages that fit best, in the order in which they stand. Then how many were
        withheld because they talk to a machine, and for how many there was no room."""
        rows = self._rows()
        at = {row.key: place for place, row in enumerate(rows)}
        scores, leaders = self._scores(rows, asked.searches)
        # What is new needs no words of the question, so without any it may fill all the room.
        room = most // 2 if asked.searches else most
        chosen = dict.fromkeys(self._newest_of(rows, at, room) if asked.latest else [])
        if asked.advice:
            best = max(scores.values(), default=1)
            for key in self._behind_the_file() & at.keys():
                scores[key] += best
        # One long passage can hold most of the searches. So that it does not keep out the short
        # one that answers, each search has its own best ones first.
        fits = sorted(scores, key=lambda key: (-scores[key], at[key]))
        good = [*dict.fromkeys([*leaders, *fits])]
        left = most - sum(rows[at[key]].length for key in chosen)
        chosen |= dict.fromkeys(fitting([one for one in good if one not in chosen], rows, at, left))
        found, withheld = self._opened(rows, sorted(at[key] for key in chosen))
        return found, withheld, len(set(good) - chosen.keys())

    def _rows(self) -> list[Row]:
        reports = (
            select(
                *(ReportPassage.text_id, ReportPassage.number, ReportPassage.part_id),
                *(ReportPassage.kind, func.length(ReportPassage.text)),
            )
            .join(ReportPart, ReportPart.id == ReportPassage.part_id)
            .where(ReportPassage.text_id.in_(self._reports), ReportPart.state == "found")
            .order_by(ReportPassage.text_id, ReportPassage.number)
        )
        news = (
            select(
                *(AnnouncementPassage.announcement_id, AnnouncementPassage.number),
                *(AnnouncementPassage.document_id, AnnouncementPassage.kind),
                func.length(AnnouncementPassage.text),
            )
            .where(AnnouncementPassage.announcement_id.in_(self._news))
            .order_by(AnnouncementPassage.announcement_id, AnnouncementPassage.number)
        )
        return [
            Row(("report", number, passage), part, kind, length)
            for number, passage, part, kind, length in self._session.execute(reports)
        ] + [
            Row(("announcement", number, passage), page, kind, length)
            for number, passage, page, kind, length in self._session.execute(news)
        ]

    def _scores(
        self, rows: Sequence[Row], phrases: Sequence[str]
    ) -> tuple[defaultdict[Key, float], list[Key]]:
        """How well each passage fits, and the best few of each search."""
        scores: defaultdict[Key, float] = defaultdict(float)
        if not phrases:
            return scores, []
        of_reports = select(
            *(ReportPassage.text_id, ReportPassage.number, words_of(ReportPassage.text))
        ).where(ReportPassage.text_id.in_(self._reports))
        of_news = select(
            *(AnnouncementPassage.announcement_id, AnnouncementPassage.number),
            words_of(AnnouncementPassage.text),
        ).where(AnnouncementPassage.announcement_id.in_(self._news))
        kinds = {one.key: one.kind for one in rows}
        ranks: dict[Key, list[float | None]] = {}
        for number, passage, found in self._hits(of_reports, phrases):
            ranks["report", number, passage] = found
        for number, passage, found in self._hits(of_news, phrases):
            ranks["announcement", number, passage] = found
        ranks = {key: found for key, found in ranks.items() if key in kinds}
        weights = weights_of(ranks.values(), len(rows), len(phrases))
        for key, found in ranks.items():
            scores[key] = score_of(found, weights)
        for at, title in enumerate(rows):
            if title.kind != "heading" or title.key not in ranks:
                continue
            for one in rows[at + 1 : at + 1 + UNDER_A_HEADING]:
                if one.group == title.group and one.kind != "heading":
                    scores[one.key] += scores[title.key] / 2
        for key, found in self._file_ranks(phrases):
            if key in kinds:
                scores[key] += score_of(found, weights) / 2
        # A heading alone answers nothing.
        for key in [key for key in scores if kinds[key] == "heading"]:
            del scores[key]
        return scores, leaders_of({key: ranks[key] for key in scores if key in ranks})

    def _file(self) -> CompanyFile | None:
        """The analyst's newest file. Its sentences lead to passages, and are no source."""
        return self._session.scalars(
            select(CompanyFile)
            .where(CompanyFile.company_id == self._company.id)
            .order_by(CompanyFile.id.desc())
            .limit(1)
        ).first()

    def _file_ranks(self, phrases: Sequence[str]) -> Iterable[tuple[Key, list[float | None]]]:
        file = self._file()
        if file is None:
            return
        held = select(
            FileSentence.file_id, FileSentence.position, words_of(FileSentence.text)
        ).where(FileSentence.file_id == file.id)
        sentences = {one.position: one for one in file.sentences}
        for _, position, found in self._hits(held, phrases):
            yield from ((key, found) for key in keys_of(sentences[position]))

    def _hits(
        self, held: Select[Any], phrases: Sequence[str]
    ) -> Iterable[tuple[int, int, list[float | None]]]:
        for row in self._session.execute(ranked(held, phrases)):
            values: Sequence[Any] = row
            yield values[0], values[1], list(values[2:])

    def _behind_the_file(self) -> set[Key]:
        file = self._file()
        return {
            key
            for sentence in (file.sentences if file else [])
            if sentence.section in OPEN_PARTS
            for key in keys_of(sentence)
            if key[1] in self._reports
        }

    def _newest_of(self, rows: Sequence[Row], at: Mapping[Key, int], most: int) -> list[Key]:
        """The first words of the announcements, each from its press release if there is one: of the
        newest few, of the newest with results, and of the others back in time while there is
        room. `start` then says how far back that was."""
        pages: dict[int, list[Row]] = defaultdict(list)
        for row in rows:
            if row.key[0] == "announcement":
                pages[row.group].append(row)
        begins: dict[int, list[Row]] = {}
        for number, one in self._news.items():
            for page in [*one.documents[1:], *one.documents[:1]]:
                rows_of = pages[page.id]
                if page is one.documents[0]:
                    rows_of = self._behind_the_cover(rows_of)
                if any(row.kind != "heading" for row in rows_of):
                    begins[number] = rows_of
                    break
        first = list(begins)[: self._newest]
        results = self._with_results(begins)
        must = [*first, *([results] if results and results not in first else [])]
        found: list[Key] = []
        read: list[int] = []
        for number in [*must, *(one for one in begins if one not in must)]:
            mine = [row.key for row in begins[number] if row.kind != "heading"][:OF_THE_NEWEST]
            fits = list(fitting(mine, rows, at, most))
            if number not in must and len(fits) < len(mine):
                break
            if fits:
                read.append(number)
                found += fits
                most -= sum(rows[at[key]].length for key in fits)
        whole = {row.key for page in begins.values() for row in page if row.kind != "heading"}
        self.start = "" if whole <= set(found) else self._told(read, list(begins))
        if silent := len(self._news) - len(begins):
            count = "1 announcement" if silent == 1 else f"{silent} announcements"
            self.start = f"{self.start} {count} had no text that could be read.".strip()
        return found

    def _behind_the_cover(self, page: Sequence[Row]) -> list[Row]:
        texts = self._texts({row.key for row in page[:COVER]})
        for at, row in enumerate(page[:COVER]):
            if ITEM.match(texts.get(row.key, "")):
                return list(page[at:])
        return list(page)

    def _with_results(self, begins: Mapping[int, Sequence[Row]]) -> int | None:
        """The newest announcement of results."""
        first = {
            number: [row.key for row in page[: OF_THE_NEWEST + 1]]
            for number, page in begins.items()
            if not self._news[number].items
        }
        texts = self._texts({key for keys in first.values() for key in keys})
        for number in begins:
            if "2.02" in self._news[number].items:
                return number
            said = [texts[key] for key in first.get(number, []) if key in texts]
            if any(RESULTS.search(one) and not TO_COME.search(one) for one in said):
                return number
        return None

    def _told(self, read: Sequence[int], order: Sequence[int]) -> str:
        """In words, for an owner who would take silence on an older one for "nothing more"."""
        if not read:
            return "its announcements had no room and were not read from their start."
        until = next((at for at, one in enumerate(order) if one not in read), len(order))
        alone = [self._news[one].filed_on for one in read if order.index(one) > until]
        if until == len(order):
            since = f"{self._news[order[-1]].filed_on:%-d %B %Y}"
            each = "its one announcement" if until == 1 else f"each of its {until} announcements"
            return f"only the start of {each} since {since} was read for what is new."
        parts = []
        if until:
            newest = "announcement" if until == 1 else f"{until} announcements"
            since = f"{self._news[order[until - 1]].filed_on:%-d %B %Y}"
            parts.append(f"its newest {newest}, back to {since}")
        parts += [f"the one filed on {day:%-d %B %Y}" for day in alone]
        return (
            f"only the start of {', and of '.join(parts)}, was read for what is new. "
            f"What else it announced since {self._news[order[-1]].filed_on:%-d %B %Y} was not "
            "read for that."
        )

    def _opened(self, rows: Sequence[Row], places: Sequence[int]) -> tuple[list[Found], int]:
        above = {at: above_of(rows, at) for at in places}
        needed = [rows[at].key for at in places]
        needed += [key for heading, before in above.values() for key in [*heading, *before]]
        texts = self._texts(set(needed))
        # What is withheld is withheld as a heading and above a table too.
        shown = {key: text for key, text in texts.items() if not TO_A_MACHINE.search(text)}
        found = []
        for at in places:
            row = rows[at]
            if row.key not in shown:
                continue
            heading, before = above[at]
            is_table = row.kind == "table"
            under = " ".join(shown[key] for key in heading if key in shown)
            lead = "\n".join(shown[key] for key in before if key in shown) if is_table else ""
            # "Net sales grew 7%" below "Third quarter 2026 results" is of that quarter.
            if not is_table and names_a_time(under) and not names_a_time(shown[row.key]):
                lead = under
            found.append(
                Found(
                    company=self._company.ticker,
                    key=row.key,
                    origin=self._origin(row.key),
                    under=under,
                    kind=row.kind,
                    place=Place(shown[row.key], is_table, lead),
                )
            )
        return found, len(places) - len(found)

    def _origin(self, key: Key) -> str:
        if key[0] == "report":
            return self._reports[key[1]]
        one = self._news[key[1]]
        return f"announcement (form {one.form} filed {one.filed_on:%d %B %Y})"

    def _texts(self, keys: set[Key]) -> dict[Key, str]:
        reports = [key[1:] for key in keys if key[0] == "report"]
        news = [key[1:] for key in keys if key[0] == "announcement"]
        of_reports = select(ReportPassage.text_id, ReportPassage.number, ReportPassage.text).where(
            tuple_(ReportPassage.text_id, ReportPassage.number).in_(reports)
        )
        of_news = select(
            *(AnnouncementPassage.announcement_id, AnnouncementPassage.number),
            AnnouncementPassage.text,
        ).where(tuple_(AnnouncementPassage.announcement_id, AnnouncementPassage.number).in_(news))
        found: dict[Key, str] = {}
        for number, passage, text in self._session.execute(of_reports) if reports else []:
            found["report", number, passage] = text
        for number, passage, text in self._session.execute(of_news) if news else []:
            found["announcement", number, passage] = text
        return found


def names_a_time(text: str) -> bool:
    return bool(years_alone(text) or spans_in(text) or moments_in(text))


def words_of(text: Any) -> Any:
    return func.to_tsvector(ENGLISH, func.left(text, MOST_CHARACTERS)).label("words")


def ranked(held: Select[Any], phrases: Sequence[str]) -> Select[Any]:
    """The rows that hold all words of at least one phrase: their ids, and a rank or nothing for
    each phrase. OFFSET 0 makes PostgreSQL take each text apart once, not once for each phrase."""
    of = held.offset(0).subquery()
    words = of.c.words
    asked = [func.plainto_tsquery(ENGLISH, one) for one in phrases]
    hits = [words.op("@@")(one) for one in asked]
    ranks = [
        case((hit, func.ts_rank(words, one, 1)), else_=null())
        for hit, one in zip(hits, asked, strict=True)
    ]
    ids = [column for column in of.c if column is not words]
    return select(*ids, *ranks).where(or_(*hits))


def weights_of(ranks: Iterable[Sequence[float | None]], all_rows: int, phrases: int) -> list[float]:
    """A phrase that few passages hold says more."""
    held = [0] * phrases
    for one in ranks:
        for at, rank in enumerate(one):
            held[at] += rank is not None
    return [math.log(1 + all_rows / count) if count else 1.0 for count in held]


def leaders_of(ranks: Mapping[Key, Sequence[float | None]]) -> list[Key]:
    """The best one of each search, then the second of each, and so on."""
    phrases = len(next(iter(ranks.values()), []))
    best = []
    for at in range(phrases):
        held = [(-found, key) for key, ranked in ranks.items() if (found := ranked[at]) is not None]
        best.append([key for _, key in sorted(held)])
    places = range(BEST_OF_EACH)
    return [*dict.fromkeys(one[place] for place in places for one in best if place < len(one))]


def score_of(ranks: Sequence[float | None], weights: Sequence[float]) -> float:
    return sum(
        weight * (1 + min(rank, 1))
        for rank, weight in zip(ranks, weights, strict=True)
        if rank is not None
    )


def keys_of(sentence: FileSentence) -> list[Key]:
    return [
        ("report", one.text_id, one.passage)
        for one in sentence.sources
        if one.text_id is not None and one.passage is not None
    ]


def fitting(
    keys: Iterable[Key], rows: Sequence[Row], at: Mapping[Key, int], most: int
) -> Iterable[Key]:
    """As many as there is room for. One that is too long does not keep a shorter one out."""
    for key in keys:
        if (length := rows[at[key]].length) <= most:
            most -= length
            yield key


def above_of(rows: Sequence[Row], at: int) -> tuple[list[Key], list[Key]]:
    """The heading that a passage stands under, and for a table what is written right above it."""
    mine = rows[at]
    heading: list[Key] = []
    before: list[Key] = []
    for row in reversed(rows[:at]):
        if row.group != mine.group or (heading and len(before) == LEADS_TO):
            break
        if row.kind != "table" and len(before) < LEADS_TO:
            before.insert(0, row.key)
        if row.kind == "heading" and not heading:
            heading = [row.key]
    return heading, before if mine.kind == "table" else []
