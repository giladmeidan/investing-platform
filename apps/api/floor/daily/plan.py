"""When a run is due, and what it does. It only reads and notes: `work.py` does the work."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from floor.agents.material import texts_of
from floor.agents.models import CompanyFile, FileText
from floor.agents.scout.work import picks_of
from floor.companies import store
from floor.companies.models import Company, ReportPart, ReportText
from floor.core.settings import Settings
from floor.daily.models import FloorRun, FloorStep, FloorSwitch
from floor.record.look import still_followed

DAY = timedelta(days=1)
FOR_IDEAS = ("reports", "prices")  # all that is read of a company that is off the list
OF_THE_SEC = ("reports", "announcements")  # steps that ask it


def last_due(now: datetime, settings: Settings) -> datetime:
    """The last moment for a daily run that is not in the future."""
    today = now.astimezone(UTC).replace(
        hour=settings.daily_hour_utc, minute=0, second=0, microsecond=0
    )
    return today if today <= now else today - DAY


def is_automatic(session: Session, settings: Settings) -> bool:
    chosen = session.scalar(select(FloorSwitch.automatic))
    return settings.daily_on if chosen is None else chosen


def switch(session: Session, on: bool, now: datetime) -> None:
    values = {"automatic": on, "changed_at": now}
    session.execute(
        insert(FloorSwitch)
        .values(id=1, **values)
        .on_conflict_do_update(index_elements=["id"], set_=values)
    )


def last_daily(session: Session, now: datetime) -> datetime | None:
    """For which day the last daily run was. One from the future was made while the clock was
    wrong, and must not hold up the others until its day comes."""
    return session.scalar(select(func.max(FloorRun.due_at)).where(FloorRun.due_at <= now))


def is_due(session: Session, settings: Settings, now: datetime) -> bool:
    last = last_daily(session, now)
    return last is None or last < last_due(now, settings)


def make_daily(session: Session, settings: Settings, now: datetime) -> FloorRun:
    """One run for the last day, however many were missed before it. What is free comes first."""
    due, last = last_due(now, settings), last_daily(session, now)
    companies = store.shown(session)
    with_reports = [one for one in companies if one.reports != "none"]
    steps = [FloorStep(what="dollar"), FloorStep(what="indexes")]
    for company in companies:
        for what in ("reports", "announcements", "prices", "news"):
            if what not in OF_THE_SEC or company in with_reports:
                steps.append(FloorStep(what=what, company_id=company.id))
    for company in still_followed(session):
        for what in FOR_IDEAS:
            if what != "reports" or company.reports != "none":
                steps.append(FloorStep(what=what, company_id=company.id))
    # The ideas are looked at after all that is read, and before the files, which can take long.
    steps.append(FloorStep(what="record"))
    steps += [FloorStep(what="file", company_id=one.id) for one in with_reports]
    # Last, because a new report needs its file first. It adds a step for each idea to work out.
    if settings.scout_ideas:
        steps.append(FloorStep(what="scout"))
    # Less than a day lies between them after a change of the hour.
    missed = 0 if last is None else max((due - last) // DAY - 1, 0)
    return add(session, FloorRun(kind="daily", due_at=due, missed=missed, made_at=now), steps)


def make_files(session: Session, companies: list[Company], now: datetime) -> FloorRun:
    steps = [FloorStep(what="file", company_id=one.id) for one in companies]
    return add(session, FloorRun(kind="files", missed=0, made_at=now), steps)


def add(session: Session, run: FloorRun, steps: list[FloorStep]) -> FloorRun:
    for position, step in enumerate(steps, start=1):
        step.position, step.state = position, "open"
    run.steps = steps
    session.add(run)
    session.flush()
    return run


# --- Which file is to be written


@dataclass(frozen=True)
class Need:
    """`no_file` and `new_report`: a file can be written. The rest: there is nothing to write."""

    kind: Literal["no_file", "new_report", "not_needed", "no_text", "no_parts"]
    reports: str = ""  # the new reports, by their numbers in the database

    @property
    def is_one(self) -> bool:
        return self.kind in ("no_file", "new_report")


def need_of(session: Session, company: Company) -> Need:
    """Compares reports, not their texts: a new edition of our reading rules, or a new version
    of the questions, is no reason to pay for a file again. Any earlier version of the file
    counts, not only the newest, so a clock that was wrong when one was made changes nothing."""
    texts = texts_of(session, company)
    if not texts:
        return Need("no_text")
    known = set(
        session.scalars(
            select(ReportText.report_id)
            .join(FileText, FileText.text_id == ReportText.id)
            .join(CompanyFile, CompanyFile.id == FileText.file_id)
            .where(CompanyFile.company_id == company.id)
        )
    )
    new = [text for text in texts if text.report_id not in known]
    if not new:
        return Need("not_needed")
    found = select(ReportPart.id).where(
        ReportPart.text_id.in_([text.id for text in new]), ReportPart.state == "found"
    )
    if session.scalars(found).first() is None:
        return Need("no_parts")
    key = " ".join(str(text.report_id) for text in new)
    return Need("new_report" if known else "no_file", key)


def tries(session: Session, company_id: int, reports: str) -> int:
    """How often a run failed to write the file for these reports."""
    count = select(func.count()).where(
        FloorStep.what == "file",
        FloorStep.company_id == company_id,
        FloorStep.reports == reports,
        FloorStep.state == "failed",
    )
    return session.scalar(count) or 0


def failed_lately(
    session: Session,
    settings: Settings,
    run: FloorRun,
    company_id: int,
    reports: str,
    now: datetime,
) -> bool:
    """The next try is for the next day, also when two runs follow each other closely: a run
    asked for may fail just before a daily run is due, or during one."""
    if run.due_at is None:
        moment = run.made_at  # the owner may ask again at once
    else:
        moment = min(run.due_at, run.made_at - timedelta(hours=settings.daily_apart_hours))
    found = select(FloorStep.run_id).where(
        FloorStep.what == "file",
        FloorStep.company_id == company_id,
        FloorStep.reports == reports,
        FloorStep.state == "failed",
        FloorStep.ended_at >= moment,
        FloorStep.ended_at <= now,  # not one from a clock that was ahead
    )
    return session.scalars(found).first() is not None


def add_ideas(session: Session, run: FloorRun, settings: Settings, week: date) -> None:
    """A step for each choice of this week that was not worked out yet. Also one of an earlier day
    whose run stopped or was put off. One of an earlier week is given up."""
    there = {step.company_id for step in run.steps if step.what == "idea"}
    position = max(step.position for step in run.steps)
    for look, one in picks_of(session, week):
        ended = select(FloorStep.state).where(
            FloorStep.what == "idea",
            FloorStep.company_id == one.company_id,
            FloorStep.ended_at >= look.made_at,
        )
        states = list(session.scalars(ended))
        if (
            one.company_id in there
            or "done" in states
            or states.count("failed") >= settings.scout_tries
        ):
            continue
        position += 1
        run.steps.append(
            FloorStep(what="idea", company_id=one.company_id, position=position, state="open")
        )
    session.flush()


def failed_scouts(session: Session, week: date) -> int:
    """How often the scout's question failed in this week."""
    begin = datetime.combine(week, time(), UTC)
    count = (
        select(func.count())
        .select_from(FloorStep)
        .join(FloorRun, FloorRun.id == FloorStep.run_id)
        .where(
            FloorStep.what == "scout",
            FloorStep.state == "failed",
            FloorRun.due_at >= begin,
            FloorRun.due_at < begin + 7 * DAY,
        )
    )
    return session.scalar(count) or 0


def was_asked_for(session: Session, company_id: int) -> bool:
    """Was this company among files that the owner had written? Not one that still waits: that
    run writes it."""
    found = (
        select(FloorStep.run_id)
        .join(FloorRun, FloorRun.id == FloorStep.run_id)
        .where(
            FloorRun.kind == "files",
            FloorRun.ended_at.is_not(None),
            FloorStep.company_id == company_id,
        )
    )
    return session.scalars(found).first() is not None


def to_write(session: Session, settings: Settings) -> list[Company]:
    """What "Write the files" would write now."""
    return [
        company
        for company in store.shown(session)
        if company.reports != "none"
        and (need := need_of(session, company)).is_one
        and tries(session, company.id, need.reports) < settings.daily_tries
    ]


def highest_cost(companies: list[Company], settings: Settings) -> Decimal:
    return len(companies) * settings.ai_one_run_usd
