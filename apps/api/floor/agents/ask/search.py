"""What is looked up for a question, in what the app already stores. Code does it, not a model.

By words, with PostgreSQL's own search for English. A word that few passages have counts for more
than one that stands everywhere.
"""

from __future__ import annotations

import math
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
from floor.agents.numbers import Place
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

# A report's passage or an announcement's: which of them, its id, and the passage's number.
type Key = tuple[Literal["report", "announcement"], int, int]

ENGLISH: Any = literal_column("'english'::regconfig")
# PostgreSQL refuses to take apart a text with too many different words. No passage needs more.
MOST_CHARACTERS = 200_000
# What matches much worse than the best one is only noise.
LEAST_OF_BEST = 0.25
UNDER_A_HEADING = 2  # so many passages below a heading that matches count half of it
OF_THE_NEWEST = 5  # so many first passages of a new announcement say what it is about
FEW_COMPANIES = 2  # up to so many get all years of figures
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
        found, withheld = shelf.look(asked, share)
        for one in found:
            material.passages[f"P{len(material.passages) + 1}"] = one
        material.withheld += withheld
        searched = list(shelf.origins)
        if asked.figures or asked.advice:
            years = settings.years_shown if len(companies) <= FEW_COMPANIES else YEARS
            figures = figures_of(page_of(session, company, settings), years)
            for figure in figures.values():
                name = f"F{len(material.figures) + 1}"
                material.figures[name] = figure
                material.figure_of[name] = company.ticker
            searched += ["the figures of its accounts"] if figures else []
        material.searched.append(f"{company.name}: {', '.join(searched) or 'nothing is stored'}")
    return material


class Shelf:
    """What is stored of one company."""

    def __init__(self, session: Session, company: Company, settings: Settings, today: date) -> None:
        self._session, self._company = session, company
        self._reports = {one.id: named(used(session, one)) for one in texts_of(session, company)}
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
        self.origins = [f"its {one}" for one in self._reports.values()]
        if news:
            count = "1 announcement" if len(news) == 1 else f"{len(news)} announcements"
            self.origins.append(f"{count} filed since {news[-1].filed_on:%-d %B %Y}")

    def look(self, asked: Understood, most: int) -> tuple[list[Found], int]:
        """The passages that fit best, in the order in which they stand, and how many were
        withheld because they talk to a machine."""
        rows = self._rows()
        scores = self._scores(rows, asked.searches)
        first = self._newest_of(rows) if asked.latest else []
        if asked.advice:
            for key in self._behind_the_file():
                scores[key] += max(scores.values(), default=1)
        best = max(scores.values(), default=0)
        good = [key for key, score in scores.items() if score >= LEAST_OF_BEST * best]
        good.sort(key=lambda key: -scores[key])
        at = {row.key: place for place, row in enumerate(rows)}
        chosen = dict.fromkeys(fitting(first, rows, at, most // 2))
        left = most - sum(rows[at[key]].length for key in chosen)
        chosen |= dict.fromkeys(fitting([one for one in good if one not in chosen], rows, at, left))
        return self._opened(rows, sorted(at[key] for key in chosen))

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

    def _scores(self, rows: Sequence[Row], phrases: Sequence[str]) -> defaultdict[Key, float]:
        scores: defaultdict[Key, float] = defaultdict(float)
        if not phrases:
            return scores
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
        return scores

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

    def _newest_of(self, rows: Sequence[Row]) -> list[Key]:
        """The first words of the newest announcements, from the press release if there is one."""
        found: list[Key] = []
        for number, one in list(self._news.items())[: self._newest]:
            pages = [*one.documents[1:], *one.documents[:1]]
            for page in pages:
                mine = [
                    row.key
                    for row in rows
                    if row.key[0] == "announcement"
                    and row.key[1] == number
                    and row.group == page.id
                    and row.kind != "heading"
                ]
                if mine:
                    found += mine[:OF_THE_NEWEST]
                    break
        return found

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
            lead = "\n".join(shown[key] for key in before if key in shown) if is_table else ""
            found.append(
                Found(
                    company=self._company.ticker,
                    key=row.key,
                    origin=self._origin(row.key),
                    under=" ".join(shown[key] for key in heading if key in shown),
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
