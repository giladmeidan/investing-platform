"""The ledger: what every call may cost, written before it is made. The limits live here."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy import ColumnElement, Engine, func, select, text
from sqlalchemy.orm import Session

from floor.core.settings import Settings
from floor.llm.models import AiCall
from floor.llm.problems import AiError, Problem

Purpose = Literal["run", "test"]
State = Literal["open", "answered", "failed", "unknown", "stopped"]
LOCK = 20_061_230  # any number, as long as nothing else locks it


@dataclass(frozen=True)
class Run:
    """One pass of the agents, or one test run. All its calls share one limit."""

    purpose: Purpose
    id: str = field(default_factory=lambda: uuid.uuid4().hex)


@dataclass(frozen=True)
class Limits:
    """In US dollars."""

    month: dict[Purpose, Decimal]
    one_run: Decimal


def limits_of(settings: Settings) -> Limits:
    month: dict[Purpose, Decimal] = {
        "run": settings.ai_month_usd,
        "test": settings.ai_test_month_usd,
    }
    return Limits(month, settings.ai_one_run_usd)


def month_of(moment: datetime) -> datetime:
    """When its month began, in UTC, as in the Claude Console."""
    return moment.astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def spent(session: Session, *which: ColumnElement[bool]) -> Decimal:
    return session.scalar(select(func.coalesce(func.sum(AiCall.cost), 0)).where(*which)) or Decimal(
        0
    )


def spent_in_month(session: Session, purpose: Purpose, now: datetime) -> Decimal:
    return spent(session, AiCall.purpose == purpose, AiCall.asked_at >= month_of(now))


def cost_of_run(session: Session, run_id: str) -> Decimal:
    """What its calls count for: the real cost, or the highest where that is not known."""
    return spent(session, AiCall.run_id == run_id)


class Ledger:
    def __init__(
        self,
        engine: Engine,
        limits: Limits,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._engine = engine
        self._limits = limits
        self._now = now

    def begin(
        self, run: Run, agent: str, source: str, model: str, max_tokens: int, highest: Decimal
    ) -> int:
        """Reserves a place for a new call. Without room it is noted as stopped, and fails."""
        call = AiCall(
            run_id=run.id,
            purpose=run.purpose,
            agent=agent,
            source=source,
            model=model,
            state="open",
            cost=highest,
            max_tokens=max_tokens,
        )
        with Session(self._engine) as session, session.begin():
            self._lock(session)
            # Only now, because the wait for the lock can go on into a new month.
            now = call.asked_at = self._now()
            session.add(call)
            problem = self._stop_if_too_much(session, call, now)
            number = call.id
        if problem:
            raise AiError(problem)
        return number

    def raise_to(self, number: int, highest: Decimal) -> None:
        """Reserves all of a call that is not made yet, now that its question is counted.

        It leaves the computer now, so it belongs to the month of now.
        """
        with Session(self._engine) as session, session.begin():
            # The lock first: whoever holds it may change any row that counts.
            self._lock(session)
            now = self._now()
            call = session.get_one(AiCall, number)
            call.cost, call.asked_at = highest, now
            problem = self._stop_if_too_much(session, call, now)
        if problem:
            raise AiError(problem)

    def end(
        self,
        number: int,
        state: State,
        cost: Decimal | None = None,
        tokens: tuple[int, int] | None = None,
        problem: Problem | None = None,
    ) -> None:
        """Without a cost, the highest possible one stays."""
        with Session(self._engine) as session, session.begin():
            call = session.get_one(AiCall, number)
            call.state, call.problem, call.ended_at = state, problem, self._now()
            if cost is not None:
                call.cost = cost
            if tokens:
                call.input_tokens, call.output_tokens = tokens

    def _stop_if_too_much(self, session: Session, call: AiCall, now: datetime) -> Problem | None:
        """The sums hold this call too. Nobody else sees it before the transaction ends."""
        session.flush()
        purpose: Purpose = "run" if call.purpose == "run" else "test"
        problem: Problem | None = None
        if spent_in_month(session, purpose, now) > self._limits.month[purpose]:
            problem = "month_limit"
        elif spent(session, AiCall.run_id == call.run_id) > self._limits.one_run:
            problem = "run_limit"
        if problem:
            call.state, call.cost = "stopped", Decimal(0)
            call.problem, call.ended_at = problem, now
        return problem

    @staticmethod
    def _lock(session: Session) -> None:
        """One at a time, in every process, until the transaction ends: check and write are one."""
        session.execute(text("SELECT pg_advisory_xact_lock(:lock)"), {"lock": LOCK})
