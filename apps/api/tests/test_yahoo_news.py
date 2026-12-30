"""Reading Yahoo's news feed. Every story here is invented, in the shape of the real answer."""

from __future__ import annotations

from datetime import UTC, datetime
from xml.sax.saxutils import escape

import pytest

from floor.core.settings import Settings
from floor.sources.news import NewsError, Story
from floor.sources.news_rules import stories_of
from floor.sources.yahoo_news import YahooNews, found_in

NOW = datetime(2026, 12, 30, 12, tzinfo=UTC)
LINK = "https://finance.yahoo.com/markets/articles/invented-1.html?.tsrc=rss"


def item(
    title: str = "An invented story",
    link: str = LINK,
    at: str | None = "Tue, 29 Dec 2026 21:50:05 +0000",
) -> str:
    time = "" if at is None else f"<pubDate>{at}</pubDate>"
    return (
        f"<item><description>Never kept</description><link>{escape(link)}</link>{time}"
        f"<title>{escape(title)}</title></item>"
    )


def feed(*items: str, ticker: str = "XYZ.TA") -> bytes:
    title = f"<title>Yahoo! Finance: {ticker} News</title>"
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><rss version="2.0"><channel>'
        f"<image>{title}</image>{''.join(items)}{title}</channel></rss>"
    ).encode()


def read(body: bytes, ticker: str = "XYZ.TA") -> tuple[Story, ...]:
    return stories_of(found_in(body, ticker), NOW, Settings())


def test_a_story_as_the_feed_gives_it() -> None:
    [found] = read(feed(item("A & B: “up” <b>5%</b> &amp; more")))
    assert found == Story(
        headline="A & B: “up” <b>5%</b> &amp; more",  # unpacked once, never twice
        publisher="finance.yahoo.com",  # the feed names no publisher
        url=LINK,
        published_at=datetime(2026, 12, 29, 21, 50, 5, tzinfo=UTC),
    )


def test_the_site_of_the_link_stands_for_the_publisher() -> None:
    assert read(feed(item(link="https://www.example.com/a")))[0].publisher == "example.com"


@pytest.mark.parametrize(
    ("at", "utc"),
    [
        ("Tue, 29 Dec 2026 21:50:05 -0500", "2026-12-30T02:50:05+00:00"),
        ("Tue, 29 Dec 2026 21:50:05 GMT", "2026-12-29T21:50:05+00:00"),
    ],
)
def test_other_zones_become_utc(at: str, utc: str) -> None:
    assert read(feed(item(at=at)))[0].published_at.isoformat() == utc


@pytest.mark.parametrize(
    "bad",
    [
        item(at=None),
        item(at="yesterday"),
        item(at="Tue, 29 Dec 2026 21:50:05"),  # no zone
        item(at="Thu, 31 Dec 2026 21:50:05 +0000"),  # the future
        item(link=""),
        item(link="javascript:alert(1)"),
        item(link="https://[broken"),
        item(title=""),
    ],
)
def test_a_bad_story_does_not_take_the_good_ones_with_it(bad: str) -> None:
    good = item(link="https://example.com/good")
    assert [one.url for one in read(feed(bad, good))] == ["https://example.com/good"]


def test_nothing_written_is_a_good_answer_and_an_unknown_ticker_is_not() -> None:
    assert read(feed()) == ()
    assert read(feed(item(), ticker="xyz.ta"))  # the case does not matter
    with pytest.raises(NewsError) as error:
        read(feed(ticker=""))
    assert error.value.problem == "unknown_ticker"


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"<html><body>Busy</body></html>",
        b"<rss/>",
        feed(item())[:-20],
        feed(item(), ticker="XYZ"),  # the share in New York, not the one in Tel Aviv
        feed(item(), ticker=""),
        b'<!DOCTYPE rss [<!ENTITY a "b">]><rss><channel><title>XYZ.TA</title></channel></rss>',
        b'<?xml version="1.0" encoding="nothing"?><rss/>',
    ],
)
def test_odd_answers(body: bytes) -> None:
    with pytest.raises(NewsError) as error:
        read(body)
    assert error.value.problem == "odd"


def test_nobody_there_and_the_ticker_in_the_address() -> None:
    source = YahooNews(Settings(news_url="http://127.0.0.1:1"))
    with pytest.raises(NewsError, match=r"unreachable: rss/2.0/headline\?s=A%2F%3FB&region"):
        source.about("A/?B", "Any")
