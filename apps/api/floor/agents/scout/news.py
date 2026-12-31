"""What is new about a company since a moment, noted by code from what is stored. No model.

New is what the app read since then and what was filed since then: a report, an announcement, a
price that moved beyond its usual size, and a price that left the range of the last years of profit.
The rest stands beside it so that the scout can judge, and is no reason to look.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from itertools import count

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from floor.agents.ask.search import COVER, ITEM, RESULTS, TO_COME
from floor.agents.checks import TO_A_MACHINE
from floor.agents.ideas.material import day
from floor.agents.ideas.models import Idea, IdeaRun
from floor.agents.ideas.runs import FINAL
from floor.agents.material import percent, texts_of, used
from floor.agents.prompts import named
from floor.agents.scout.shapes import Noted
from floor.calculations.moves import Move, move_since
from floor.companies.models import (
    Announcement,
    AnnouncementDocument,
    AnnouncementPassage,
    Company,
)
from floor.companies.page import Period, page_of
from floor.companies.price_page import is_old, price_page_of
from floor.companies.price_reading import current
from floor.companies.valuation_page import valuation_page_of
from floor.core.settings import Settings

# What the numbers of an 8-K say, for those that can change what a share is worth.
ITEMS = {
    "1.01": "an important contract",
    "1.02": "a contract that ended",
    "1.03": "bankruptcy",
    "1.05": "a cyber attack",
    "2.01": "a purchase or sale that is completed",
    "2.02": "results",
    "2.03": "new debt",
    "2.04": "debt that is due early",
    "2.05": "closures or job cuts",
    "2.06": "a write-down",
    "3.01": "its place on the exchange",
    "3.02": "new shares sold privately",
    "4.01": "a change of auditor",
    "4.02": "earlier accounts that are not reliable",
    "5.01": "a change of control",
    "5.02": "directors and managers",
    "5.07": "votes of shareholders",
}
PRICE = "price"
LARGE = frozenset({"1.01", "1.02", "1.03", "2.01", "2.02", "2.06", "4.02", "5.01"})
OUTCOMES = {
    "stands": "and it stands",
    "doubts": "with doubts",
    "rejected": "and the challenger rejected it",
    "none": "and found none",
}


@dataclass
class News:
    """What was noted of one company."""

    company: Company
    facts: list[Noted]
    unread: list[str] = field(default_factory=list)  # what could not be read just now

    @property
    def is_new(self) -> bool:
        return any(one.new for one in self.facts)

    @property
    def is_large(self) -> bool:
        return any(one.large for one in self.facts)


def news_of(
    session: Session,
    companies: Iterable[Company],
    since: Mapping[int, datetime],
    today: date,
    settings: Settings,
    unread: Mapping[int, Sequence[str]],
) -> list[News]:
    """Of each company since its own moment, or since the last look for an idea on it: what that
    one read is new no more."""
    numbers = count(1)
    found = []
    for company in companies:
        begin = since[company.id]
        begin = max(begin, last_idea_at(session, company) or begin)
        notes = notes_of(session, company, begin, today, settings)
        missing = list(unread.get(company.id, ()))
        if price_is_old(session, company, today, settings) and PRICE not in missing:
            missing.append(PRICE)
        if notes and missing:
            notes.append(note(f"There may be more: {not_read(missing)}"))
        for one in notes:
            one.id = f"N{next(numbers)}"
        found.append(News(company, notes, missing))
    return found


def not_read(missing: Sequence[str]) -> str:
    """Missing is missing, and never "nothing new" (invariant 6)."""
    *first, last = missing
    names = f"{', '.join(first)} and {last}" if first else last
    return f"its {names} could not be read this time."


def price_is_old(session: Session, company: Company, today: date, settings: Settings) -> bool:
    closes = current(session, company.ticker)
    return not closes or is_old(closes[-1].day, today, settings)


def last_idea_at(session: Session, company: Company) -> datetime | None:
    """Also one that was worked out to its end and left no card."""
    made = session.scalar(select(func.max(Idea.made_at)).where(Idea.company_id == company.id))
    tried = session.scalar(
        select(func.max(IdeaRun.started_at)).where(
            IdeaRun.company_id == company.id, IdeaRun.problem.in_(FINAL)
        )
    )
    return max((one for one in (made, tried) if one), default=None)


def notes_of(
    session: Session, company: Company, since: datetime, today: date, settings: Settings
) -> list[Noted]:
    reports = reports_since(session, company, since, settings)
    news = announcements_since(session, company, since, settings)
    price = price_notes(session, company, since, today, settings)
    moved = any(one.new for one in price)
    every = [announced(session, one, settings) for one in news]
    # Results stay in, however many papers came after them. In the order of their days.
    first = sorted(range(len(every)), key=lambda at: not every[at].large)[: settings.scout_news]
    shown = [every[at] for at in sorted(first)]
    for one in shown:
        # When the price moved beyond its usual size beside it, the market took it for large.
        one.large = one.large or moved
    if older := len(news) - len(shown):
        words = "1 more announcement" if older == 1 else f"{older} more announcements"
        shown.append(note(f"It filed {words} since then, all smaller or older."))
    # Also beside a price alone: whether the business goes on as before decides what a fall means.
    is_news = any(one.new for one in (*reports, *shown, *price))
    figures = figure_notes(session, company, settings) if is_news else []
    return [*reports, *shown, *price, *figures, *idea_notes(session, company)]


def note(text: str, new: bool = False, large: bool = False, **more: str) -> Noted:
    return Noted(id="", text=text, new=new, large=large, **more)


# --- What it filed


def first_day(since: datetime, settings: Settings) -> date:
    """A report can be read days after it was filed. But one that is read late because the company
    is new on the list, or because our reading rules changed, is no news."""
    return since.astimezone(UTC).date() - timedelta(days=settings.scout_late_days)


def reports_since(
    session: Session, company: Company, since: datetime, settings: Settings
) -> list[Noted]:
    return [
        note(
            f"It filed its {named(used(session, one))} on {day(one.report.filed_on)}.",
            new=True,
            large=True,
            url=one.report.url,
        )
        for one in texts_of(session, company)
        if one.read_at > since and one.report.filed_on >= first_day(since, settings)
    ]


def announcements_since(
    session: Session, company: Company, since: datetime, settings: Settings
) -> list[Announcement]:
    """Newest first."""
    return list(
        session.scalars(
            select(Announcement)
            .where(
                Announcement.company_id == company.id,
                Announcement.sec_id == company.sec_id,
                Announcement.text_read_at > since,
                Announcement.filed_on >= first_day(since, settings),
            )
            .order_by(Announcement.filed_on.desc(), Announcement.number.desc())
        )
    )


def announced(session: Session, one: Announcement, settings: Settings) -> Noted:
    begins = beginning(session, one, settings.scout_characters)
    about = [ITEMS[item] for item in one.items if item in ITEMS]
    words = f" about {', '.join(about)}" if about else ""
    titles = [page.title for page in [*one.documents[1:], *one.documents[:1]] if page.title]
    title = titles[0] if titles and not TO_A_MACHINE.search(titles[0]) else ""
    said = f': "{title}"' if title else ""
    is_large = bool(LARGE & set(one.items)) or (not one.items and has_results(title, begins))
    return note(
        f"It filed an announcement (form {one.form}){words} on {day(one.filed_on)}{said}.",
        new=True,
        large=is_large,
        begins=begins,
        url=one.url,
    )


def has_results(title: str, begins: str) -> bool:
    """A form 6-K does not say what it is about."""
    first = [title, *begins.split("\n")[:3]]
    return any(RESULTS.search(one) and not TO_COME.search(one) for one in first)


def beginning(session: Session, one: Announcement, most: int) -> str:
    """The first words of the press release, or else of the main page behind its cover."""
    for document in [*one.documents[1:], *one.documents[:1]]:
        if document.why_not is None:
            texts = texts_in(session, document, is_main=document is one.documents[0])
            if texts:
                return "\n".join(texts)[:most]
    return ""


def texts_in(session: Session, document: AnnouncementDocument, is_main: bool) -> list[str]:
    rows = session.execute(
        select(AnnouncementPassage.kind, AnnouncementPassage.text)
        .where(AnnouncementPassage.document_id == document.id)
        .order_by(AnnouncementPassage.number)
        .limit(2 * COVER)
    ).all()
    if is_main:
        begin = next((at for at, row in enumerate(rows[:COVER]) if ITEM.match(row.text)), 0)
        rows = rows[begin:]
    return [row.text for row in rows if row.kind == "text" and not TO_A_MACHINE.search(row.text)]


# --- Its price


def price_notes(
    session: Session, company: Company, since: datetime, today: date, settings: Settings
) -> list[Noted]:
    closes = current(session, company.ticker)
    if not closes or is_old(closes[-1].day, today, settings):
        return []
    begin = known_day(since, settings)
    move = move_since(
        *(closes, begin, settings.price_gap_days),
        *(settings.scout_usual_part, settings.scout_least_moves),
    )
    found = [note(move_words(move, settings), new=move.beyond)] if move else []
    found += against_profit(session, company, move, today, settings)
    page = price_page_of(session, company, None, "month", today, settings)
    if page.last and page.last.year_change.value is not None and page.last.year_change.since:
        then = page.last.year_change.since
        change = moved(page.last.year_change.value)
        found.append(note(f"Its share price {change} since the close of {day(then)}."))
    return found


def known_day(moment: datetime, settings: Settings) -> date:
    """The last day whose close could be known then. A look in the early hours knows the day
    before, and what the price did later that day is news for the next one."""
    return (moment.astimezone(UTC) - timedelta(hours=settings.scout_close_hour_utc)).date()


def moved(change: float) -> str:
    shown = percent(abs(change))
    if shown == percent(0):
        return "did not move"
    return f"{'rose' if change > 0 else 'fell'} {shown}"


def move_words(move: Move, settings: Settings) -> str:
    size = "more than usual" if move.beyond else "not more than usual"
    days = "1 day" if move.closes == 1 else f"{move.closes} days"
    return (
        f"Its share price {moved(float(move.change))} from the close of {day(move.since.day)} to "
        f"that of {day(move.until.day)}, {size}: in the year before, "
        f"{settings.scout_usual_part * 100:.0f}% of its moves over {days} of trading were "
        f"at most {percent(float(move.usual))}."
    )


def full_year(end: date | None, today: date, settings: Settings) -> str:
    """A past value has the profit of a year just ended, and today's can have an old one."""
    if end is None or (today - end).days <= settings.scout_old_profit_days:
        return "its last full financial year"
    return (
        f"its last full financial year, which ended on {day(end)}; what it earned since is not "
        "counted"
    )


def against_profit(
    session: Session, company: Company, move: Move | None, today: date, settings: Settings
) -> list[Noted]:
    """New only in the look after the price left the range of its last years, or came back."""
    page = valuation_page_of(session, company, today, settings)
    now = page.today.years if page.today else None
    if page.today is None or now is None or page.lowest is None or page.highest is None:
        return []
    ends = sum(one.years is not None for one in page.past)
    lowest, highest = round(page.lowest, 1), round(page.highest, 1)

    def place(years: float) -> str:
        """As it is shown: 28.6 is not below 28.6."""
        if round(years, 1) < lowest:
            return "below"
        return "above" if round(years, 1) > highest else "within"

    # The same profit with the price of then. A new report is news by itself.
    then = now * float(move.since.value / move.until.value) if move else now
    return [
        note(
            f"The price is {now:.1f} years of the profit of {page.today.label}, "
            f"{full_year(page.today.year_end, today, settings)}. At the ends of {ends} of its last "
            f"{len(page.past)} financial years it was {lowest:.1f} to {highest:.1f} years of the "
            f"profit of the year that had just ended, so it is {place(now)} that range now.",
            new=place(now) != place(then),
        )
    ]


# --- What helps to judge the news


def figure_notes(session: Session, company: Company, settings: Settings) -> list[Noted]:
    """How the newest period compares with the same one a year before."""
    page = page_of(session, company, settings)
    periods = ended_last(page.quarters, page.years)
    if not periods:
        return []
    now = periods[0]
    before = a_year_before(now.end or date.min, periods)
    return [
        note(line)
        for name, measure in (
            ("Sales growth", "sales_growth"),
            ("The operating margin", "operating_margin"),
        )
        if (line := ratio_words(name, measure, now, before))
    ]


def ended_last(quarters: Sequence[Period], years: Sequence[Period]) -> Sequence[Period]:
    """After an annual report the years, for a fourth quarter is never reported by itself."""
    begun = [one for one in (quarters, years) if one and one[0].end]
    return max(begun, key=lambda one: one[0].end or date.min, default=[])


def a_year_before(end: date, periods: Sequence[Period]) -> Period | None:
    """By its last day: a quarter can be missing between them. A financial year has 52 or 53
    weeks."""
    return next(
        (one for one in periods if one.end and 350 <= (end - one.end).days <= 380),
        None,
    )


def ratio_words(name: str, measure: str, now: Period, before: Period | None) -> str:
    value = getattr(now, measure).value
    if value is None:
        return ""
    earlier = getattr(before, measure).value if before else None
    beside = f", and in {before.label} it was {percent(earlier)}" if before and earlier else ""
    return f"{name} was {percent(value)} in {now.label}{beside}."


def idea_notes(session: Session, company: Company) -> list[Noted]:
    last = session.scalars(
        select(Idea).where(Idea.company_id == company.id).order_by(Idea.made_at.desc()).limit(1)
    ).first()
    if last is None:
        return []
    when = day(last.made_at.astimezone(UTC).date())
    return [note(f"The floor last looked for an idea on {when}, {OUTCOMES[last.outcome]}.")]
