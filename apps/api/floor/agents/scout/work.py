"""A look at all companies: is something new, may it be worked out, and which does the scout choose?

Once in a week that begins on Saturday it looks at everything. On the other days only at companies
with results or another large announcement, as long as the week has ideas left. Code decides whether
the scout is asked at all, and which of its choices count.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal, Protocol

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from floor.agents.ideas.checking import looked_at
from floor.agents.ideas.prompts import question_for_look
from floor.agents.ideas.runs import why_not
from floor.agents.ideas.shapes import Item
from floor.agents.prompts import CHECKER
from floor.agents.scout.checking import picked
from floor.agents.scout.models import ScoutCompany, ScoutLook
from floor.agents.scout.news import News, news_of, not_read
from floor.agents.scout.prompts import SCOUT, VERSION, question_for_scout
from floor.agents.scout.shapes import Offered, Picked
from floor.companies import store
from floor.companies.models import Company
from floor.core.settings import Settings
from floor.llm.ask import Asker, off_because
from floor.llm.ledger import Run, spent_in_month
from floor.llm.model import Question
from floor.llm.problems import AiError

log = logging.getLogger("floor.agents")

SATURDAY = 5
State = Literal["nothing_new", "open_idea", "not_now", "limited", "passed_over"]
Kind = Literal["weekly", "between"]
Outcome = Literal["quiet", "unread", "nobody", "none", "chosen"]
# used_up: the week has no idea left. nothing_large: no reason to look between two Saturdays.
# floor_limit: the month has reached the limit of the floor's own search.
Said = Outcome | Literal["used_up", "nothing_large", "floor_limit"]


class Asks(Protocol):
    """An `Asker`, or answers that a test plays."""

    def ask(self, run: Run, question: Question[Any]) -> Any: ...


@dataclass
class Seen:
    """A company in a look, and what becomes of it."""

    news: News
    state: State
    why: str = ""


@dataclass
class Rules:
    """Whom the floor leaves alone."""

    open_ideas: Collection[int]
    taken: Collection[int]  # chosen this week
    settings: Settings
    today: date


# --- The week


def week_of(day: date) -> date:
    """The Saturday with which its week began."""
    return day - timedelta(days=(day.weekday() - SATURDAY) % 7)


def end_of(week: date, settings: Settings) -> datetime:
    """When the first run of the next week is due."""
    return datetime.combine(week + timedelta(days=7), time(settings.daily_hour_utc), UTC)


def picks_of(session: Session, week: date) -> list[tuple[ScoutLook, ScoutCompany]]:
    """What was chosen in that week, in the order in which it is worked out."""
    looks = session.scalars(select(ScoutLook).where(ScoutLook.week == week).order_by(ScoutLook.id))
    return [
        (look, one)
        for look in looks
        for one in sorted(look.companies, key=lambda one: one.rank or 0)
        if one.state == "chosen"
    ]


def has_room(session: Session, settings: Settings, now: datetime) -> bool:
    """Whether one more idea at its highest cost stays inside the month's limit for the search."""
    spent = spent_in_month(session, "run", now)
    return spent + settings.ai_one_run_usd <= settings.scout_month_usd


def seen_until(
    session: Session, companies: Sequence[Company], kind: Kind, now: datetime, settings: Settings
) -> dict[int, datetime]:
    """For each company the last look that counts. One in which it could not be worked out, such as
    before its file was written, does not: its news waits for the next look."""
    counts = ScoutCompany.state != "not_now"
    if kind == "weekly":
        counts = counts & (ScoutLook.kind == "weekly")
    rows = session.execute(
        select(
            ScoutCompany.company_id,
            func.max(ScoutLook.made_at).filter(counts),
            func.min(ScoutLook.since),
        )
        .join(ScoutLook, ScoutLook.id == ScoutCompany.look_id)
        .where(ScoutLook.made_at <= now)  # not one from a clock that was ahead
        .group_by(ScoutCompany.company_id)
    )
    # Without one that counts, from where the first look began.
    last: dict[int, datetime] = {company_id: at or began for company_id, at, began in rows}
    first = now - timedelta(days=settings.scout_first_days)
    return {one.id: last.get(one.id, first) for one in companies}


# --- One look


def look(
    engine: Engine,
    settings: Settings,
    asker: Callable[[], Asker | None],
    now: datetime,
    week: date,
    open_ideas: Collection[int],
    reasons: Mapping[str, int],
    unread: Mapping[int, Sequence[str]],
    begins: Callable[[str], None],
) -> Said:
    """What came of it. `unread` says of each company what could not be read just now. A look is
    stored, unless there was no reason for one. `begins` is told the id of the AI calls before the
    first one. A question that fails raises, and nothing is stored."""
    # The companies are read again after the question, when this session is closed.
    with Session(engine, expire_on_commit=False) as session, session.begin():
        taken = {one.company_id for _, one in picks_of(session, week)}
        left = settings.scout_ideas - len(taken)
        kind = kind_of(session, week)
        if left <= 0:
            return "used_up"
        companies = store.shown(session)
        since = seen_until(session, companies, kind, now, settings)
        news = news_of(session, companies, since, now.date(), settings, unread)
        if kind == "between":
            news = [one for one in news if one.is_large]
            if not news:
                return "nothing_large"
        if not any(one.is_new for one in news):
            quiet: Outcome = "unread" if any(one.unread for one in news) else "quiet"
            store_look(session, week, kind, since, now, quiet, sorted_out(session, news))
            return quiet
        if problem := off_because(settings):
            raise AiError(problem)
        seen = sorted_out(session, news, Rules(open_ideas, taken, settings, now.date()))
        offered = [offer_of(one.news) for one in seen if one.state == "passed_over"]
        if not offered:
            # On Saturday the owner reads why. On another day the next run finds them again.
            if kind == "weekly":
                store_look(session, week, kind, since, now, "nobody", seen)
            return "nobody"
        if not has_room(session, settings, now):
            return "floor_limit"
    ask = asker()
    if ask is None:
        raise AiError("no_key")
    run = Run("run")
    begins(run.id)
    picks, refused = choose(ask, run, offered, left, reasons)
    outcome: Outcome = "chosen" if picks else "none"
    with Session(engine) as session, session.begin():
        row = store_look(session, week, kind, since, now, outcome, seen, picks)
        row.run_id, row.refused, row.prompts = run.id, refused, VERSION
        row.answered_by, row.scout, row.checker = ask.source, SCOUT, CHECKER
    fields = {"run": run.id, "offered": len(offered), "chosen": len(picks), "refused": refused}
    log.info("the scout chose", extra={"fields": fields})
    return outcome


def kind_of(session: Session, week: date) -> Kind:
    found = select(ScoutLook.id).where(ScoutLook.week == week, ScoutLook.kind == "weekly")
    return "weekly" if session.scalars(found).first() is None else "between"


def sorted_out(session: Session, news: Sequence[News], rules: Rules | None = None) -> list[Seen]:
    """Which companies the scout may choose: those that stay `passed_over` unless it does. Without
    rules, none has news."""
    seen = []
    for one in news:
        words = not_read(one.unread) if one.unread else ""
        if rules and one.company.id in rules.open_ideas:
            seen.append(Seen(one, "open_idea", f"An idea is open. But {words}" if words else ""))
        elif not one.is_new and words:
            seen.append(Seen(one, "not_now", words[0].upper() + words[1:]))
        elif not rules or not one.is_new:
            seen.append(Seen(one, "nothing_new"))
        elif one.company.id in rules.taken:
            seen.append(Seen(one, "not_now", "The floor chose it already this week."))
        elif why := why_not(session, one.company, rules.settings, rules.today):
            # Nothing to wait for where there are no reports: its news counts as seen.
            state: State = "limited" if one.company.reports == "none" else "not_now"
            seen.append(Seen(one, state, f"{why} But {words}" if words else why))
        else:
            seen.append(Seen(one, "passed_over"))
    return seen


def offer_of(news: News) -> Offered:
    return Offered(ticker=news.company.ticker, name=news.company.name, facts=news.facts)


def choose(
    ask: Asks, run: Run, offered: Sequence[Offered], most: int, reasons: Mapping[str, int]
) -> tuple[list[Picked], int]:
    answer = ask.ask(run, question_for_scout(offered, most, reasons))
    picks, refused = picked(answer, offered, most)
    by_ticker = {one.ticker: one for one in offered}
    return [checked(ask, run, by_ticker[one.ticker], one) for one in picks], refused


def checked(ask: Asks, run: Run, of: Offered, one: Picked) -> Picked:
    """The fact checker reads the reason beside the facts that it names. When it adds one of its
    own, or nobody could check it, its words are not shown. The facts stay, and so does the choice:
    the scout has given it and was paid."""
    if not one.why:
        return one
    facts = [fact for fact in of.facts if fact.id in one.named]
    texts = [text for fact in facts for text in (fact.text, *fact.begins.split("\n")) if text]
    items = [Item(part="reason", point=1, kind="fact", text=t, written=t) for t in texts]
    try:
        found = looked_at(ask.ask(run, question_for_look(of.name, one.why, items)))
    except AiError as error:
        log.warning("a reason was not checked", extra={"fields": {"why": error.problem}})
        return one.model_copy(update={"why": ""})
    return one if found.finding == "supported" else one.model_copy(update={"why": ""})


def store_look(
    session: Session,
    week: date,
    kind: Kind,
    since: Mapping[int, datetime],
    now: datetime,
    outcome: Outcome,
    seen: Sequence[Seen],
    picks: Sequence[Picked] = (),
) -> ScoutLook:
    ranks = {one.ticker: (rank, one) for rank, one in enumerate(picks, start=1)}
    row = ScoutLook(
        week=week,
        kind=kind,
        # Of most companies. The news of one that waited goes back further.
        since=max((since[one.news.company.id] for one in seen), default=now),
        made_at=now,
        outcome=outcome,
        refused=0,
    )
    for at, one in enumerate(seen, start=1):
        rank, pick = ranks.get(one.news.company.ticker, (None, None))
        row.companies.append(
            ScoutCompany(
                company_id=one.news.company.id,
                position=at,
                state="chosen" if pick else one.state,
                facts=[fact.model_dump() for fact in one.news.facts],
                rank=rank,
                named=pick.named if pick else [],
                why=pick.why if pick else one.why,
            )
        )
    session.add(row)
    return row
