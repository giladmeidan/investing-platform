"""What the Floor activity screen shows of the runs."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from floor.agents.ideas import runs as idea_runs
from floor.agents.ideas.models import IdeaRun
from floor.agents.models import FileRun
from floor.agents.runs import WORDS as OF_FILES
from floor.companies.models import Company
from floor.core import locks
from floor.core.settings import Settings
from floor.daily.models import FloorRun, FloorStep
from floor.daily.plan import DAY, highest_cost, is_automatic, is_due, last_due, to_write
from floor.daily.work import LOCK, NOT_NOW
from floor.llm.ask import off_because
from floor.llm.ledger import limits_of, spent_in_month
from floor.llm.models import AiCall
from floor.llm.problems import SAID

What = Literal[
    "dollar",
    "indexes",
    "reports",
    "announcements",
    "prices",
    "news",
    "record",
    "file",
    "scout",
    "idea",
]
StepState = Literal["open", "done", "failed", "put_off", "dropped"]

GOOD = {
    "read": "updated",
    "nothing_new": "no new one",
    "new_report": "a new one was read",
    "new_announcement": "new ones were read",
    "none": "it files none with the SEC",
    "written": "written",
    "not_needed": "no new report, so it stays as it is",
    "no_file": "none yet, and a first one is written only when you ask for it",
    "no_text": "none, because no report's text could be read yet",
    "no_parts": "not written, because no main part was found in the new report",
    "ideas_checked": "looked at, and none ended",
    "ideas_ended": "looked at, and at least one ended; the Ideas screen says which",
    "failed_today": "it failed not long ago; the next daily run tries it again",
    # The floor's own search for ideas.
    "scout_chosen": "looked at every company with news, and chose",
    "scout_none": "looked at every company with news, and found none worth working out",
    "scout_quiet": "nothing new at any company, so no AI was asked",
    "scout_unread": "nothing new at the companies that could be read, so no AI was asked",
    "scout_nobody": "something is new, but at no company that can be worked out now",
    "scout_nothing_large": "no results or other large announcement was read since the last look",
    "scout_used_up": "this week's ideas are chosen already",
    "scout_week_over": "not done, because its week was over; the next run looks again",
    "week_over": "not worked out, because its week was over",
    "scout_gave_up": "not tried again this week, because it failed before",
    "idea_stands": "worked out, and it stands",
    "idea_doubts": "worked out, with doubts",
    "idea_rejected": "worked out, and the challenger rejected it",
    "idea_none": "worked out, and there is no honest reason to buy now",
    "no_card": "worked out, but no card came of it; the company's page says why",
    "looked_meanwhile": "not worked out, because you had the floor look meanwhile",
    "gave_up": "not tried again for these reports; the button on the company's page still works",
}
FAULT = "something unexpected happened in the app; the logs of the API say what"
OF_THE_SEC = {
    "unreachable": "the SEC did not answer in time",
    "refused": "the SEC refused",
    "no_contact": "the SEC wants to know who is reading, and SEC_CONTACT in .env is empty",
    "unknown_company": "the SEC has no company with this sec_id",
    "odd": "the SEC's answer could not be used",
    "fault": FAULT,
}
OF_YAHOO = {
    "unreachable": "Yahoo did not answer in time",
    "refused": "Yahoo refused",
    "unknown_ticker": "Yahoo has nothing under this ticker",
    "odd": "Yahoo's answer could not be used",
    "fault": FAULT,
}


OF_IDEAS = {
    **idea_runs.WORDS,
    "busy": "waited too long for another idea; the next run goes on with it",
    "floor_limit": "waits, because the month has reached the limit of the floor's own search",
    "not_ready": "waits; the company's page says what is missing",
}


WORKED_OUT = ("idea_stands", "idea_doubts", "idea_rejected", "idea_none", "no_card")


class ShownStep(BaseModel):
    ticker: str | None  # empty: the dollar rate, the indexes or the ideas
    what: What
    state: StepState
    said: str  # how it ended, in words; empty while it is open
    started_at: datetime | None
    ended_at: datetime | None
    cost: Decimal  # US dollars, of the calls made during this step


class ShownRun(BaseModel):
    """`interrupted`: the app stopped in the middle of it, and goes on with it in a moment."""

    id: int
    kind: Literal["daily", "files"]
    state: Literal["waiting", "running", "interrupted", "done", "switched_off", "overtaken"]
    due_at: datetime | None
    missed: int  # days before this one that had no run
    started_at: datetime | None
    ended_at: datetime | None
    cost: Decimal
    new_reports: list[str]  # the tickers of the companies
    announced: list[str]
    written: list[str]
    looked_for: list[str]  # an idea was looked for by the floor itself
    failed: int  # steps
    put_off: int  # files
    steps: list[ShownStep]


class Offer(BaseModel):
    """What "Write the files" would do now."""

    tickers: list[str]
    highest: Decimal  # the most that it can cost
    one_file: Decimal
    tries: int
    left: Decimal  # of this month's limit
    why_not: str | None


class Waits(BaseModel):
    """Files that wait for something that is not theirs."""

    tickers: list[str]
    why: str
    until: datetime | None  # when that is known


class CallsOf(BaseModel):
    run_id: str
    ticker: str
    kind: Literal["file", "idea"]


class FloorPage(BaseModel):
    automatic: bool
    hour_utc: int
    next_at: datetime | None  # empty: automatic runs are off
    due_now: bool  # it begins within a minute
    offer: Offer
    waits: Waits | None
    runs: list[ShownRun]  # the last ones, newest first
    files: list[CallsOf]  # what the last AI calls were for


def floor_page_of(session: Session, settings: Settings, now: datetime) -> FloorPage:
    automatic, companies = is_automatic(session, settings), to_write(session, settings)
    # The lock is let go after a run's end is written. Asked in this order, a run that ends just
    # now is never taken for one that was interrupted.
    working = locks.is_held(session, LOCK, 0)
    rows = session.scalars(
        select(FloorRun).order_by(FloorRun.id.desc()).limit(settings.daily_runs_shown)
    ).all()
    waits = waits_of(session, settings, now, companies, automatic)
    return FloorPage(
        automatic=automatic,
        hour_utc=settings.daily_hour_utc,
        next_at=last_due(now, settings) + DAY if automatic else None,
        due_now=automatic and is_due(session, settings, now),
        offer=offer_of(session, settings, now, companies, waits),
        waits=waits,
        runs=[run_of(session, row, working) for row in rows],
        files=files_of(session, settings),
    )


def run_of(session: Session, run: FloorRun, working: bool) -> ShownRun:
    state: Literal["waiting", "running", "interrupted", "done", "switched_off", "overtaken"]
    if run.ended_at:
        state = run.why or "done"  # type: ignore[assignment]  # checked by the database
    elif run.started_at is None:
        state = "waiting"
    else:
        state = "running" if working else "interrupted"
    steps = [step_of(session, step) for step in run.steps]
    return ShownRun(
        id=run.id,
        kind=run.kind,  # type: ignore[arg-type]  # checked by the database
        state=state,
        due_at=run.due_at,
        missed=run.missed,
        started_at=run.started_at,
        ended_at=run.ended_at,
        cost=sum((step.cost for step in steps), Decimal(0)),
        new_reports=tickers_of(run, "reports", "new_"),
        announced=tickers_of(run, "announcements", "new_"),
        written=tickers_of(run, "file", "written"),
        looked_for=[
            step.company.ticker
            for step in run.steps
            if step.company and step.what == "idea" and (step.note or "") in WORKED_OUT
        ],
        failed=sum(step.state == "failed" for step in steps),
        put_off=sum(step.state == "put_off" and step.what == "file" for step in steps),
        steps=steps,
    )


def tickers_of(run: FloorRun, what: What, begins: str) -> list[str]:
    return [
        step.company.ticker
        for step in run.steps
        if step.company and step.what == what and (step.note or "").startswith(begins)
    ]


def step_of(session: Session, step: FloorStep) -> ShownStep:
    return ShownStep(
        ticker=step.company.ticker if step.company else None,
        what=step.what,  # type: ignore[arg-type]  # these two: checked by the database
        state=step.state,  # type: ignore[arg-type]
        said=said_of(step),
        started_at=step.started_at,
        ended_at=step.ended_at,
        cost=cost_of(session, step),
    )


def said_of(step: FloorStep) -> str:
    if step.state == "dropped":
        return "not done"
    if step.note is None:
        return ""
    if step.state == "done":
        return GOOD[step.note]
    if step.what == "file":
        busy = "waited too long for another file; the next run writes it"
        return busy if step.note == "busy" else OF_FILES[step.note]
    if step.what in ("scout", "idea"):
        return OF_IDEAS[step.note]
    if step.what in ("reports", "announcements"):
        text = step.note.startswith("text_")
        new, page = step.note.startswith("new_"), "page_" in step.note
        said = OF_THE_SEC[re.sub(r"^(text_|new_page_|page_)", "", step.note)]
        if step.state == "put_off":
            return f"not asked, because before that {said}"
        if page:
            begun = "new ones were read, but not all" if new else "one could not be read"
            return f"{begun}: {said}"
        return f"the figures were read, but not the report's text: {said}" if text else said
    return OF_YAHOO[step.note]


def cost_of(session: Session, step: FloorStep) -> Decimal:
    """A file that goes on on another day has one run of the analyst and two steps here. Each
    call counts in the step that made it."""
    run_id = step.file_run_id or step.ai_run_id
    if run_id is None or step.started_at is None:
        return Decimal(0)
    calls = select(func.coalesce(func.sum(AiCall.cost), 0)).where(
        AiCall.run_id == run_id, AiCall.asked_at >= step.started_at
    )
    if step.ended_at:
        calls = calls.where(AiCall.asked_at <= step.ended_at)
    return session.scalar(calls) or Decimal(0)


def offer_of(
    session: Session,
    settings: Settings,
    now: datetime,
    companies: list[Company],
    waits: Waits | None,
) -> Offer:
    left = max(settings.ai_month_usd - spent_in_month(session, "run", now), Decimal(0))
    problem = off_because(settings)
    waiting = select(FloorRun.id).where(FloorRun.kind == "files", FloorRun.ended_at.is_(None))
    why_not = None
    if problem:
        why_not = SAID[problem]
    elif session.scalars(waiting).first() is not None:
        why_not = "They are being written."
    elif left == 0:
        why_not = "This month's limit is used up."
    elif waits and waits.until and left < settings.ai_one_run_usd:
        # A run has already tried, and the owner has not raised the limit since.
        why_not = "What is left of this month's limit is too little for them."
    return Offer(
        tickers=[one.ticker for one in companies],
        highest=highest_cost(companies, settings),
        one_file=limits_of(settings).one_run,
        tries=settings.daily_tries,
        left=left,
        why_not=why_not,
    )


def waits_of(
    session: Session,
    settings: Settings,
    now: datetime,
    companies: list[Company],
    automatic: bool,
) -> Waits | None:
    """What the last run with files put off, as long as it is still to be written."""
    last = session.scalars(
        select(FloorRun)
        .join(FloorRun.steps)
        .where(FloorStep.what == "file", FloorStep.state.in_(("done", "failed", "put_off")))
        .order_by(FloorRun.id.desc())
        .limit(1)
    ).first()
    wanted = {company.id for company in companies}
    put_off = [
        step
        for step in (last.steps if last else [])
        if step.what == "file"
        and step.state == "put_off"
        and step.note in NOT_NOW
        and step.company_id in wanted
    ]
    if not put_off:
        return None
    note, until = put_off[0].note or "", None
    if note == "month_limit" and settings.ai_month_usd > 0:
        until = next_month(put_off[0].ended_at or now)
        if until <= now:
            return None  # the next run finds a new month
        if automatic:
            due = last_due(until, settings)
            until = due if due >= until else due + DAY
    return Waits(
        tickers=[step.company.ticker for step in put_off if step.company],
        why=OF_FILES[note],
        until=until,
    )


def next_month(moment: datetime) -> datetime:
    """When it begins, in UTC, as the ledger counts."""
    first = moment.astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return (first + timedelta(days=32)).replace(day=1)


def files_of(session: Session, settings: Settings) -> list[CallsOf]:
    found: list[CallsOf] = []
    kinds: tuple[tuple[Literal["file", "idea"], type[FileRun] | type[IdeaRun]], ...] = (
        ("file", FileRun),
        ("idea", IdeaRun),
    )
    for kind, runs in kinds:
        rows = session.execute(
            select(runs.id, Company.ticker)
            .join(Company, Company.id == runs.company_id)
            .join(AiCall, AiCall.run_id == runs.id)
            .group_by(runs.id, Company.ticker)
            .order_by(func.max(AiCall.asked_at).desc())
            .limit(settings.ai_runs_shown)
        )
        found += [CallsOf(run_id=run_id, ticker=ticker, kind=kind) for run_id, ticker in rows]
    return found
