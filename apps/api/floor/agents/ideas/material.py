"""What an idea is made from, taken from what is stored: the company's file with the passages behind
it, the announcements since the last report, our figures, and the price against the profit.

It is collected once, at the start of a run. A stored passage or figure never changes, and the price
is the one that is logged with the idea.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from itertools import zip_longest

from sqlalchemy import select
from sqlalchemy.orm import Session

from floor.agents.checks import TO_A_MACHINE
from floor.agents.ideas.shapes import (
    GivenFact,
    IdeaPlan,
    Known,
    KnownValue,
    LoggedPrice,
    Measure,
    NewsUsed,
    Span,
    Statement,
)
from floor.agents.ideas.wrong_if import AMOUNTS, PARTS, Rules, known_price, price
from floor.agents.material import (
    LEADS_TO,
    Given,
    cut,
    figures_of,
    passages_of,
    percent,
    texts_of,
    used,
)
from floor.agents.models import CompanyFile
from floor.agents.numbers import Place
from floor.agents.prompts import lines_of, named
from floor.companies.announcement_page import state_of
from floor.companies.models import (
    Announcement,
    AnnouncementDocument,
    AnnouncementPassage,
    AnnouncementReading,
    Company,
    Figure,
    Report,
)
from floor.companies.page import Period, page_of
from floor.companies.price_page import price_page_of
from floor.companies.price_reading import current
from floor.companies.text_reading import newest_reports
from floor.companies.valuation_page import ValuationPage, valuation_page_of
from floor.core.settings import Settings

# Of the announcements. A and Q are the reports', F is a figure of ours, and P and V are what code
# says about the price.
LETTERS = "BCDEGHIJKLMNORSTUWXYZ"
# What a file is about, in the order in which its passages are given while there is room.
FIRST = ("changes", "risks", "earning", "business")
ALWAYS_UNSEEN = (
    "News, web pages, and what rivals, customers or analysts say. The floor reads only what the "
    "company itself has filed.",
    "The notes to the accounts, where one-off payments and debts are explained.",
)


@dataclass(frozen=True)
class Held:
    """The passages by the names that the models know them by."""

    given: dict[str, Given]
    announcement: dict[str, int]  # the announcement, by the letter of its passages


def rules_of(settings: Settings) -> Rules:
    return Rules(
        short_days=settings.idea_short_days,
        long_days=settings.idea_long_days,
        least_days=settings.idea_test_least_days,
        least_fall=settings.idea_test_least_fall,
        most_fall=settings.idea_test_most_fall,
        reach=settings.idea_test_reach,
        report_days=settings.idea_report_days,
    )


def newest_file(session: Session, company: Company) -> CompanyFile | None:
    return session.scalars(
        select(CompanyFile)
        .where(CompanyFile.company_id == company.id)
        .order_by(CompanyFile.id.desc())
        .limit(1)
    ).first()


def last_report(session: Session, company: Company) -> Report | None:
    return max(
        newest_reports(session, company).values(), key=lambda one: one.filed_on, default=None
    )


def since_report(session: Session, company: Company) -> list[Announcement]:
    """The announcements since the last report, newest first, as on the company's page."""
    last = last_report(session, company)
    if last is None:
        return []
    return list(
        session.scalars(
            select(Announcement)
            .where(
                Announcement.company_id == company.id,
                Announcement.sec_id == company.sec_id,
                Announcement.filed_on >= last.filed_on,
            )
            .order_by(Announcement.filed_on.desc(), Announcement.number.desc())
        )
    )


def with_text(rows: Sequence[Announcement]) -> list[Announcement]:
    return [
        row
        for row in rows
        if row.text_read_at and any(one.why_not is None for one in row.documents)
    ]


def published(session: Session, company: Company) -> list[str]:
    """Everything that an idea can rest on, by names that never change. Something new in here is
    a reason to look again at a company whose idea was rejected."""
    reports = {f"report {one.report_id}" for one in texts_of(session, company)}
    news = {f"announcement {one.id}" for one in with_text(since_report(session, company))}
    return sorted(reports | news)


def plan_of(session: Session, company: Company, settings: Settings, today: date) -> IdeaPlan:
    file = newest_file(session, company)
    if file is None:
        raise ValueError("a company without a file")
    texts = [used(session, one.text) for one in file.texts]
    letters = {one.text_id: one.letter for one in texts}
    by_section = sorted(file.sentences, key=lambda one: (FIRST.index(one.section), one.position))
    facts = [
        GivenFact(
            text=one.text,
            passages=[
                f"{letters[source.text_id]}{source.passage}"
                for source in one.sources
                if source.text_id is not None
            ],
        )
        for one in by_section
    ]
    page = page_of(session, company, settings)
    valuation = valuation_page_of(session, company, today, settings)
    logged = price_of(session, company, settings, today)
    if logged is None:
        raise ValueError("a company without a price")
    news, withheld, unseen = news_of(session, company, settings)
    parts = [f"{part} of its {one.which} report" for one in texts for part in one.missing]
    return IdeaPlan(
        company=company.name,
        today=today,
        file_id=file.id,
        texts=texts,
        news=news,
        # One with only our own figures says nothing that their list does not say.
        facts=[one for one in facts if one.passages],
        figures=figures_of(page),
        statements=statements_of(session, company, settings, today, logged, valuation),
        known=known_of(session, company, page.years, page.quarters, logged, settings),
        price=logged,
        withheld=file.withheld + withheld,
        unseen=[
            *ALWAYS_UNSEEN,
            *(f"The {part}: the app could not find it." for part in parts),
            *([] if page.quarters else ["Quarterly figures: the SEC's data has none."]),
            *(
                ["How many years of profit the price is: there is no certain number."]
                if valuation.today is None or valuation.today.years is None
                else []
            ),
            *unseen,
        ],
    )


# --- Announcements


def news_of(
    session: Session, company: Company, settings: Settings
) -> tuple[list[NewsUsed], int, list[str]]:
    """The newest ones that have a text, how many passages were withheld, and what is missing."""
    rows = since_report(session, company)
    readable = with_text(rows)
    chosen = readable[: min(settings.idea_announcements, len(LETTERS))]
    found, withheld = [], 0
    for letter, row in zip(LETTERS, chosen, strict=False):
        given = passages_in(session, row.id, letter)
        shown = [one for one in given.values() if not TO_A_MACHINE.search(one.place.text)]
        withheld += len(given) - len(shown)
        if not shown:
            continue
        is_long = sum(len(one.place.text) for one in shown) > settings.idea_news_characters
        about = f", items {', '.join(row.items)}" if row.items else ""
        found.append(
            NewsUsed(
                letter=letter,
                announcement_id=row.id,
                name=f"announcement (form {row.form}{about}, filed {row.filed_on:%d %B %Y})",
                numbers=[one.number for one in shown],
                pieces=cut(shown, settings.file_piece_characters) if is_long else [],
            )
        )
    return found, withheld, unseen_news(session, company, rows, readable, len(chosen), settings)


def unseen_news(
    session: Session,
    company: Company,
    rows: Sequence[Announcement],
    readable: Sequence[Announcement],
    chosen: int,
    settings: Settings,
) -> list[str]:
    reading = session.get(AnnouncementReading, company.id)
    if reading is None or reading.sec_id != company.sec_id or reading.read_at is None:
        return ["Its announcements since the last report: the app has not read them."]
    unseen = []
    if reading.problem:
        unseen.append(
            f"Announcements after {reading.read_at:%d %B %Y}: the last reading of them failed."
        )
    if without := len(rows) - len(readable):
        unseen.append(f"The text of {counted(without)} since the last report.")
    partly = sum(state_of(one, settings) == "partly" for one in readable[:chosen])
    if partly:
        unseen.append(f"Pages or pictures of {counted(partly)} that the app could not read.")
    if older := len(readable) - chosen:
        unseen.append(f"{counted(older)} since the last report, older than those it read.")
    return unseen


def counted(count: int) -> str:
    return f"{count} announcement{'' if count == 1 else 's'}"


def passages_in(session: Session, announcement_id: int, letter: str) -> dict[str, Given]:
    rows = session.scalars(
        select(AnnouncementPassage)
        .join(AnnouncementDocument, AnnouncementDocument.id == AnnouncementPassage.document_id)
        .where(
            AnnouncementPassage.announcement_id == announcement_id,
            AnnouncementDocument.why_not.is_(None),
        )
        .order_by(AnnouncementPassage.number)
    )
    given: dict[str, Given] = {}
    above: list[str] = []
    document = None
    for row in rows:
        above = above if row.document_id == document else []
        document = row.document_id
        is_table = row.kind == "table"
        before = "\n".join(above[-LEADS_TO:]) if is_table else ""
        given[f"{letter}{row.number}"] = Given(
            announcement_id, row.number, row.kind, Place(row.text, is_table, before)
        )
        # What is withheld from the models is withheld as the words above a table too.
        if not is_table and not TO_A_MACHINE.search(row.text):
            above.append(row.text)
    return given


def held_of(session: Session, plan: IdeaPlan) -> Held:
    given = passages_of(session, plan.texts)
    for one in plan.news:
        mine = passages_in(session, one.announcement_id, one.letter)
        given |= {name: held for name, held in mine.items() if held.number in one.numbers}
    return Held(given, {one.letter: one.announcement_id for one in plan.news})


def names_of(plan: IdeaPlan) -> dict[str, str]:
    """What each letter stands for, for the models."""
    return {one.letter: named(one) for one in plan.texts} | {
        one.letter: one.name for one in plan.news
    }


def given_to_all(plan: IdeaPlan, news: Sequence[GivenFact], held: Held, most: int) -> list[str]:
    """The names of the passages that the analyst and the challenger read in full: the short
    announcements, and then those behind the facts, as long as there is room. A fact of the file
    and one of the announcements take turns, so that neither keeps the other out."""
    short = [
        f"{one.letter}{number}" for one in plan.news if not one.pieces for number in one.numbers
    ]
    turns = [one for pair in zip_longest(plan.facts, news) for one in pair if one]
    marks, chosen, size = names_of(plan), [], 0
    for name in dict.fromkeys([*short, *(name for one in turns for name in one.passages)]):
        place = held.given[name].place
        length = as_sent(place, f'id="{name}" from="{marks[name[0]]}"')
        if size + length <= most and not TO_A_MACHINE.search(place.text):
            chosen.append(name)
            size += length
    return chosen


def as_sent(place: Place, mark: str) -> int:
    """How long a passage is for a model, with the marks around it. They can be longer than a
    short passage itself, and the numbers of a table take about twice the tokens of words."""
    length = sum(len(line) for line in lines_of(place, mark))
    return 2 * length if place.is_table else length


# --- Our own numbers


def price_of(
    session: Session, company: Company, settings: Settings, today: date
) -> LoggedPrice | None:
    """The last closing price. None: there is none, or it is old."""
    page = price_page_of(session, company, None, "month", today, settings)
    if page.last is None or page.last.old or page.own_currency is None or page.reading is None:
        return None
    return LoggedPrice(
        value=page.last.value,
        currency=page.own_currency,
        day=page.last.day,
        source=page.reading.source or "",
    )


def statements_of(
    session: Session,
    company: Company,
    settings: Settings,
    today: date,
    logged: LoggedPrice,
    valuation: ValuationPage,
) -> dict[str, Statement]:
    """Whole sentences about the price. A model may name one, and writes no price itself."""
    page = price_page_of(session, company, None, "month", today, settings)
    shown = price(logged.value, logged.currency)
    found = {"P1": Statement(text=f"One share cost {shown} at the close of {day(logged.day)}.")}
    if page.last and page.last.year_change.value is not None and page.last.year_change.since:
        change = page.last.year_change.value
        way = (
            f"{percent(abs(change))} {'more' if change > 0 else 'less'} than at"
            if change
            else "the same as at"
        )
        since = page.last.year_change.since
        found["P2"] = Statement(
            text=f"At the close of {day(logged.day)} one share cost {way} the close of "
            f"{day(since)}."
        )
    now = valuation.today
    if now and now.years is not None and now.profit:
        ids = figure_ids(session, company, now.label)
        found["V1"] = Statement(
            text=f"The price is {now.years:.1f} years of profit, counted with the profit per share "
            f"of the last full financial year, {now.label}.",
            figures=ids,
        )
        ends = [one for one in valuation.past if one.years is not None]
        if valuation.lowest is not None and valuation.highest is not None:
            found["V2"] = Statement(
                text=f"At the ends of {len(ends)} of its last {len(valuation.past)} financial "
                f"years it was between {valuation.lowest:.1f} and {valuation.highest:.1f} years "
                "of the profit of the year that had just ended.",
                figures=[at for one in ends for at in figure_ids(session, company, one.label)],
            )
    return found


def figure_ids(session: Session, company: Company, label: str) -> list[int]:
    """The profit per share of a year, as it is stored now."""
    return list(
        session.scalars(
            select(Figure.id).where(
                Figure.company_id == company.id,
                Figure.measure == "profit_per_share",
                Figure.span == "year",
                Figure.label == label,
                Figure.replaced_at.is_(None),
            )
        )
    )


def day(moment: date) -> str:
    return f"{moment.day} {moment:%B %Y}"


def known_of(
    session: Session,
    company: Company,
    years: Sequence[Period],
    quarters: Sequence[Period],
    logged: LoggedPrice,
    settings: Settings,
) -> list[Known]:
    """What a "wrong if" can be about, with its past."""
    first = logged.day - timedelta(days=settings.idea_price_past_days)
    prices = [(one.day, one.value) for one in current(session, company.ticker)]
    found = [known_price(prices, logged, first)]
    for measure in (*AMOUNTS, *PARTS):
        found.append(known_in(measure, "year", years))
    for measure in PARTS:
        found.append(known_in(measure, "quarter", quarters))
    return [one for one in found if one]


def known_in(measure: Measure, span: Span, periods: Sequence[Period]) -> Known | None:
    """None when the newest period does not have it: then the company does not report it now."""
    values: list[KnownValue] = []
    currency = None
    for at, period in enumerate(periods):
        value, unit, filed_on = None, None, None
        if measure in PARTS:
            part = getattr(period, measure).value
            value = None if part is None else Decimal(str(part))
            filed_on = period.sales.report.filed_on if period.sales else None
        elif held := getattr(period, measure):
            value, unit, filed_on = held.value, held.currency, held.report.filed_on
        if at == 0:
            if value is None or period.end is None:
                return None
            currency = unit
        if value is not None and period.end and unit == currency:
            values.append(
                KnownValue(label=period.label, end=period.end, value=value, filed_on=filed_on)
            )
    return Known(measure=measure, span=span, currency=currency, values=values) if values else None


def places_of(names: Sequence[str], given: Mapping[str, Given]) -> dict[str, Place]:
    return {name: given[name].place for name in names}
