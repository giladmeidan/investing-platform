"""Reads headlines from Yahoo's RSS feed of a ticker (ADR-004). Its terms: show the headline as it
is, name Yahoo, and link to the article."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import quote, urlsplit
from xml.etree import ElementTree

from floor.core.settings import Settings
from floor.sources.news import NewsError, Story
from floor.sources.news_rules import Clock, clock, stories_of
from floor.sources.web import Pace, Web, WebError
from floor.sources.yahoo import WHO

FEED = "rss/2.0/headline?s={}&region=US&lang=en-US"
NO_TIME = datetime.max.replace(tzinfo=UTC)  # so the rules leave the story out

log = logging.getLogger("floor.news")


class YahooNews:
    source = "Yahoo Finance"

    def __init__(self, settings: Settings, now: Clock = clock) -> None:
        self.settings = settings
        self.now = now
        self.web = Web(
            settings.news_url,
            Pace(settings.news_requests_per_second),
            settings.news_timeout_seconds,
            settings.news_max_bytes,
        )

    def about(self, ticker: str, name: str) -> tuple[Story, ...]:
        """By the ticker alone: a name can belong to several companies."""
        try:
            answer = self.web.get(FEED.format(quote(ticker, safe="")), WHO)
        except WebError as error:
            raise NewsError(error.problem, str(error)) from None
        if answer is None:
            raise NewsError("odd", f"no feed for {ticker}")
        return stories_of(found_in(answer, ticker), self.now(), self.settings)


def found_in(answer: bytes, ticker: str) -> list[Story]:
    """Every item of the feed as it stands. The rules decide which of them can be used."""
    if b"<!DOCTYPE" in answer or b"<!ENTITY" in answer:  # never in a feed; can blow up a reader
        raise NewsError("odd", f"{ticker}: the feed defines its own entities")
    try:
        feed = ElementTree.fromstring(answer)
    except (ElementTree.ParseError, ValueError, LookupError) as error:
        raise NewsError("odd", f"{ticker}: no feed, {type(error).__name__}") from None
    channel = feed.find("channel")
    if feed.tag != "rss" or channel is None:
        raise NewsError("odd", f"{ticker}: another kind of answer")
    items = channel.findall("item")
    # The title names the ticker, also when nothing was written. Without a name Yahoo does not
    # know the ticker (seen on 49 of 368 tickers; those tried had no prices either).
    title = (channel.findtext("title") or "").upper().split()
    if title == ["YAHOO!", "FINANCE:", "NEWS"] and not items:
        raise NewsError("unknown_ticker", f"no news feed for {ticker}")
    if ticker.upper() not in title:
        raise NewsError("odd", f"{ticker}: the feed is not about this ticker")
    return [story_of(item) for item in items]


def story_of(item: ElementTree.Element) -> Story:
    link = (item.findtext("link") or "").strip()
    return Story(
        headline=item.findtext("title") or "",
        publisher=site_of(link),
        url=link,
        published_at=time_in(item.findtext("pubDate") or ""),
    )


def site_of(link: str) -> str:
    """The feed does not name the publisher, so this is the site that the link opens."""
    try:
        return (urlsplit(link).hostname or "").removeprefix("www.")
    except ValueError:
        return ""


def time_in(value: str) -> datetime:
    try:
        return parsedate_to_datetime(value)
    except ValueError:
        return NO_TIME
