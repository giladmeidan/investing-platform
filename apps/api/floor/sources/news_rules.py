"""The rules every news reader uses. What comes from outside is kept as text, or not at all."""

from __future__ import annotations

import logging
import unicodedata
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from floor.core.settings import Settings
from floor.sources.news import NewsError, Story

log = logging.getLogger("floor.news")

type Clock = Callable[[], datetime]


def clock() -> datetime:
    return datetime.now(UTC)


# Invisible marks that turn the reading direction, and so can make a text look like another.
DIRECTION_MARKS = frozenset(
    "\u061c\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
)

# Signs that show nothing. The last ones can spell out whole hidden sentences.
UNSEEN = frozenset("\u200b\u2060\ufeff") | {chr(code) for code in range(0xE0000, 0xE0080)}


def stories_of(found: Sequence[Story], now: datetime, settings: Settings) -> tuple[Story, ...]:
    """The usable stories of one answer. A bad one is left out; an answer of only bad ones
    is odd."""
    good = tuple(story for one in found if (story := checked(one, now, settings)))
    if left_out := len(found) - len(good):
        log.warning("stories left out", extra={"fields": {"left_out": left_out, "of": len(found)}})
    if found and not good:
        raise NewsError("odd", "not one story of the answer could be used")
    return good


def checked(story: Story, now: datetime, settings: Settings) -> Story | None:
    headline = text_of(story.headline, settings.news_headline_chars)
    publisher = text_of(story.publisher, settings.news_publisher_chars)
    published_at = time_of(story.published_at, now + timedelta(minutes=settings.news_ahead_minutes))
    if not headline or not publisher or published_at is None:
        return None
    if not is_web_link(story.url, settings.news_url_bytes):
        return None
    return Story(headline, publisher, story.url, published_at)


def text_of(value: str, length: int) -> str:
    """Without signs that cannot be seen, spaces joined, not too long."""
    kept = "".join(
        sign
        for sign in value
        # Cc: control signs. Cs: half a sign, which no database takes.
        if sign.isspace()
        or (sign not in DIRECTION_MARKS | UNSEEN and unicodedata.category(sign) not in ("Cc", "Cs"))
    )
    text = " ".join(kept.split())
    if not any(unicodedata.category(sign)[0] in "LNPS" for sign in text):
        return ""  # nothing that can be seen
    return text if len(text) <= length else text[: length - 1] + "…"


def is_web_link(url: str, most_bytes: int) -> bool:
    """`http` or `https` with a host, no user name, no spaces or signs that cannot be seen."""
    # A browser reads a backslash as a slash, so the site would not be the one we name.
    if not url.isprintable() or " " in url or "\\" in url or len(url.encode()) > most_bytes:
        return False
    try:
        parts = urlsplit(url)
        _ = parts.port  # raises for one that is no number
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname) and "@" not in parts.netloc


def time_of(value: datetime, latest: datetime) -> datetime | None:
    """In UTC. Without a zone it says nothing, and from the future it is wrong."""
    if value.utcoffset() is None or value > latest:
        return None
    try:
        return value.astimezone(UTC)
    except OverflowError:  # the first day of year 1, ahead of UTC
        return None
