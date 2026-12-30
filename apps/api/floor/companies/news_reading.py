"""Reads a company's news and stores it: all of a reading, or nothing of it."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.orm import Session

from floor.companies.models import Company, NewsReading, NewsStory
from floor.sources.news import News, NewsError, NewsProblem, Story

log = logging.getLogger("floor.news")


def refresh(session: Session, company: Company, source: News) -> NewsProblem | None:
    """None when it worked. After a problem the stories are the ones from before."""
    company_id, ticker, name = company.id, company.ticker, company.name
    session.rollback()  # the source can be slow: no transaction stays open meanwhile
    problem: NewsProblem
    try:
        stories = source.about(ticker, name)
        with session.begin():
            save(session, company_id, source.source, stories)
        return None
    except NewsError as error:
        problem, why = error.problem, str(error)
    except (DataError, IntegrityError) as error:
        # The values themselves stay out of the log.
        problem, why = "odd", f"the database refused it: {type(error).__name__}"
    log.warning("reading news failed", extra={"fields": {"ticker": ticker, "why": why}})
    with session.begin():
        note(session, company_id, tried_at=datetime.now(UTC), problem=problem)
    return problem


def save(session: Session, company_id: int, source: str, stories: tuple[Story, ...]) -> None:
    now = datetime.now(UTC)
    # First, because it holds the company's row: two readings are stored one after the other.
    note(session, company_id, source=source, read_at=now, tried_at=now, problem=None)
    # One row for a link, so of two with one link the earliest stays.
    latest_first = sorted(stories, key=lambda one: one.published_at, reverse=True)
    by_link = {story.url: story for story in latest_first}
    if not by_link:
        return
    new = insert(NewsStory).values(
        [
            {
                "company_id": company_id,
                "source": source,
                "headline": story.headline,
                "publisher": story.publisher,
                "url": story.url,
                "published_at": story.published_at,
                "read_at": now,
            }
            for story in by_link.values()
        ]
    )
    changed = ("source", "headline", "publisher", "published_at", "read_at")
    session.execute(
        new.on_conflict_do_update(
            index_elements=["company_id", "url"],
            set_={name: new.excluded[name] for name in changed},
        )
    )


def note(session: Session, company_id: int, **values: object) -> None:
    """How a reading went. What is not given stays, as the last good one does after a failure."""
    session.execute(
        insert(NewsReading)
        .values(company_id=company_id, **values)
        .on_conflict_do_update(index_elements=["company_id"], set_=values)
    )
