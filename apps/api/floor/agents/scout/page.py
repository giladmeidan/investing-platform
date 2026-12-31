"""What the screens show of the floor's own looks for ideas, from what is stored."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from floor.agents.ideas.models import Idea, IdeaRun
from floor.agents.ideas.page import IdeaRow, row_of
from floor.agents.ideas.runs import WORDS
from floor.agents.scout.models import ScoutCompany, ScoutLook
from floor.agents.scout.shapes import Noted
from floor.agents.scout.work import Kind, Outcome, end_of, has_room, picks_of, week_of
from floor.core.settings import Settings
from floor.llm.ledger import cost_of_run, spent_in_month


class SeenFact(BaseModel):
    text: str
    new: bool
    named: bool  # the scout gave it as a reason
    url: str | None


class SeenCompany(BaseModel):
    ticker: str
    name: str
    state: Literal["nothing_new", "open_idea", "not_now", "limited", "passed_over", "chosen"]
    why: str  # of a choice in the scout's words, else in ours; empty: there is nothing to say
    facts: list[SeenFact]
    idea: IdeaRow | None  # what came of a choice
    said: str  # of a choice without one: how it stands


class ShownLook(BaseModel):
    id: int
    kind: Kind
    since: datetime
    made_at: datetime
    outcome: Outcome
    refused: int
    answered_by: str | None
    scout: str | None
    cost: Decimal
    companies: list[SeenCompany]  # the chosen ones first


class ScoutPage(BaseModel):
    on: bool
    a_week: int  # so many ideas at most
    this_week: int  # so many are chosen
    limit: Decimal  # of the month, for the floor's own search
    spent: Decimal  # in this month, by all that runs
    one_idea: Decimal  # the most that one can cost
    stopped: bool  # there is no room for one more this month
    looks: list[ShownLook]  # newest first


def scout_page_of(session: Session, settings: Settings, now: datetime) -> ScoutPage:
    # As the daily run counts: before its hour it is still the day before.
    today = (now.astimezone(UTC) - timedelta(hours=settings.daily_hour_utc)).date()
    looks = session.scalars(
        select(ScoutLook).order_by(ScoutLook.id.desc()).limit(settings.scout_looks_shown)
    )
    return ScoutPage(
        on=settings.scout_ideas > 0,
        a_week=settings.scout_ideas,
        this_week=len(picks_of(session, week_of(today))),
        limit=settings.scout_month_usd,
        spent=spent_in_month(session, "run", now),
        one_idea=settings.ai_one_run_usd,
        stopped=not has_room(session, settings, now),
        looks=[shown(session, settings, one, week_of(today)) for one in looks],
    )


def shown(session: Session, settings: Settings, look: ScoutLook, week: date) -> ShownLook:
    order = ["chosen", "passed_over", "open_idea", "not_now", "limited", "nothing_new"]
    companies = sorted(look.companies, key=lambda one: (order.index(one.state), one.rank or 0))
    return ShownLook(
        id=look.id,
        kind=look.kind,  # type: ignore[arg-type]  # these two: checked by the database
        since=look.since,
        made_at=look.made_at,
        outcome=look.outcome,  # type: ignore[arg-type]
        refused=look.refused,
        answered_by=look.answered_by,
        scout=look.scout,
        cost=cost_of_run(session, look.run_id) if look.run_id else Decimal(0),
        companies=[
            company_of(session, look, one, look.week == week, end_of(look.week, settings))
            for one in companies
        ],
    )


def company_of(
    session: Session, look: ScoutLook, one: ScoutCompany, this_week: bool, until: datetime
) -> SeenCompany:
    """What began after its week, `until`, did not come of this choice."""
    idea, said = None, ""
    if one.state == "chosen":
        idea = session.scalars(
            select(Idea)
            .join(IdeaRun, IdeaRun.id == Idea.run_id)
            .where(
                Idea.company_id == one.company_id,
                Idea.made_at > look.made_at,
                IdeaRun.started_at < until,
            )
            .order_by(Idea.id)
            .limit(1)
        ).first()
        if idea is None:
            said = how_it_stands(session, look, one, this_week, until)
    facts = [Noted.model_validate(fact) for fact in one.facts]
    return SeenCompany(
        ticker=one.company.ticker,
        name=one.company.name,
        state=one.state,  # type: ignore[arg-type]  # checked by the database
        why=one.why,
        facts=[
            SeenFact(text=fact.text, new=fact.new, named=fact.id in one.named, url=fact.url)
            for fact in facts
        ],
        idea=row_of(idea) if idea else None,
        said=said,
    )


def how_it_stands(
    session: Session, look: ScoutLook, one: ScoutCompany, this_week: bool, until: datetime
) -> str:
    run = session.scalars(
        select(IdeaRun)
        .where(
            IdeaRun.company_id == one.company_id,
            IdeaRun.started_at > look.made_at,
            IdeaRun.started_at < until,
        )
        .order_by(IdeaRun.started_at.desc())
        .limit(1)
    ).first()
    if run and run.problem:
        return WORDS[run.problem]
    if run:
        return "It is being worked out."
    if one.company.hidden_at:
        return "It is no longer on your list, so it is not worked out."
    return "Not worked out yet." if this_week else "It was not worked out in its week."
