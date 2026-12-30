"""What a company's page shows of the news, from what is stored."""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from floor.companies.models import Company, NewsReading, NewsStory
from floor.core.settings import Settings
from floor.sources.news import NewsProblem, Story


class LastNewsReading(BaseModel):
    source: str | None
    read_at: datetime | None
    tried_at: datetime
    problem: NewsProblem | None


class NewsItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    headline: str
    publisher: str
    url: str
    published_at: datetime


class NewsPage(BaseModel):
    reading: LastNewsReading | None  # empty: never tried
    days: int  # how far back the stories go
    stories: list[NewsItem]  # newest first


def news_page_of(session: Session, company: Company, today: date, settings: Settings) -> NewsPage:
    reading = session.get(NewsReading, company.id)
    stories: list[Story] = []
    if reading and reading.source:
        since = datetime.combine(today - timedelta(days=settings.news_days), time(), UTC)
        rows = session.scalars(
            select(NewsStory)
            .where(
                NewsStory.company_id == company.id,
                NewsStory.source == reading.source,  # another source is a new start
                NewsStory.published_at >= since,
            )
            .order_by(NewsStory.published_at, NewsStory.id)
        )
        stories = [Story(one.headline, one.publisher, one.url, one.published_at) for one in rows]
    shown = once(stories, settings.news_double_days)[: settings.news_shown]
    return NewsPage(
        reading=LastNewsReading.model_validate(reading, from_attributes=True) if reading else None,
        days=settings.news_days,
        stories=[NewsItem.model_validate(one) for one in shown],
    )


def once(stories: Sequence[Story], days: int) -> list[Story]:
    """Each story once, newest first. Two with one link, or with one headline not far apart,
    are one, and the earliest stays."""
    links: set[str] = set()
    kept_at: dict[str, datetime] = {}  # by headline, the last one kept
    kept = []
    for story in sorted(stories, key=lambda one: one.published_at):
        headline = same_headline(story.headline)
        before = kept_at.get(headline)
        if story.url in links:
            continue
        links.add(story.url)
        if before and story.published_at - before <= timedelta(days=days):
            continue
        kept_at[headline] = story.published_at
        kept.append(story)
    return kept[::-1]


def same_headline(headline: str) -> str:
    """Without capitals, punctuation and spaces. A sign still parts words: 1.5 is not 15, and
    -5 is not 5."""
    return " ".join(re.findall(r"(?<!\w)[+\-\u2212$€£₪]+\d+|\w+", headline.casefold())) or headline
