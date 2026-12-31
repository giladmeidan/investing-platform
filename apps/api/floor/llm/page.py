"""What the Floor activity screen shows about AI: is it on, what was spent, and each call."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from floor.core.settings import Settings
from floor.llm.ask import off_because
from floor.llm.ledger import Purpose, State, limits_of, month_of, spent_in_month
from floor.llm.models import AiCall
from floor.llm.problems import SAID


class Budget(BaseModel):
    purpose: Purpose
    spent: Decimal
    limit: Decimal


class Call(BaseModel):
    id: int
    asked_at: datetime
    purpose: Purpose
    agent: str
    source: str
    model: str
    state: State
    cost: Decimal
    # The cost is the highest possible one, because the real one is not known.
    highest: bool
    input_tokens: int | None
    output_tokens: int | None
    why: str | None  # what went wrong, in words


class CallsOfRun(BaseModel):
    """The calls of one run: a company file, or a test."""

    run_id: str
    purpose: Purpose
    first_at: datetime
    last_at: datetime
    cost: Decimal
    highest: bool  # part of the cost is only the highest possible one
    calls: list[Call]  # newest first


class Activity(BaseModel):
    off: str | None  # why AI is off, in words; empty: it is on
    month: datetime  # when it began
    budgets: list[Budget]
    one_run_limit: Decimal
    runs: list[CallsOfRun]  # the last ones, newest first
    runs_in_all: int


def activity_of(session: Session, settings: Settings, now: datetime) -> Activity:
    limits = limits_of(settings)
    last = session.scalars(
        select(AiCall.run_id)
        .group_by(AiCall.run_id)
        .order_by(func.max(AiCall.asked_at).desc(), func.max(AiCall.id).desc())
        .limit(settings.ai_runs_shown)
    ).all()
    by_run: dict[str, list[Call]] = {run_id: [] for run_id in last}
    for row in session.scalars(
        select(AiCall)
        .where(AiCall.run_id.in_(last))
        .order_by(AiCall.asked_at.desc(), AiCall.id.desc())
    ):
        by_run[row.run_id].append(call_of(row, settings, now))
    off = off_because(settings)
    return Activity(
        off=SAID[off] if off else None,
        month=month_of(now),
        budgets=[
            Budget(purpose=purpose, spent=spent_in_month(session, purpose, now), limit=limit)
            for purpose, limit in limits.month.items()
        ],
        one_run_limit=limits.one_run,
        runs=[calls_of_run(run_id, calls) for run_id, calls in by_run.items()],
        runs_in_all=session.scalar(select(func.count(AiCall.run_id.distinct()))) or 0,
    )


def calls_of_run(run_id: str, calls: list[Call]) -> CallsOfRun:
    return CallsOfRun(
        run_id=run_id,
        purpose=calls[0].purpose,
        first_at=calls[-1].asked_at,
        last_at=calls[0].asked_at,
        cost=sum((call.cost for call in calls), Decimal(0)),
        highest=any(call.highest for call in calls),
        calls=calls,
    )


def call_of(row: AiCall, settings: Settings, now: datetime) -> Call:
    state: State = row.state  # type: ignore[assignment]  # the database allows no other
    why = SAID.get(row.problem) if row.problem else None  # type: ignore[call-overload]
    # The app stopped in the middle: nobody will end this call any more. Two waits, count and call.
    if state == "open" and now - row.asked_at > timedelta(seconds=3 * settings.ai_timeout_seconds):
        state, why = "unknown", SAID["no_answer"]
    return Call(
        id=row.id,
        asked_at=row.asked_at,
        purpose=row.purpose,  # type: ignore[arg-type]
        agent=row.agent,
        source=row.source,
        model=row.model,
        state=state,
        cost=row.cost,
        highest=state in ("open", "unknown"),
        input_tokens=row.input_tokens,
        output_tokens=row.output_tokens,
        why=why,
    )
