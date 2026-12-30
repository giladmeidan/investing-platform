"""Storing news, and what the screen gets of it. All stories are invented."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from floor.app import create_app
from floor.companies.list_file import ListedCompany
from floor.companies.routes import get_news, get_today
from floor.companies.store import take_in
from floor.core.database import get_session
from floor.prepare import migrate
from floor.sources.news import NewsError, Story

pytestmark = pytest.mark.database

TODAY = date(2026, 12, 30)
NOON = datetime(2026, 12, 29, 12, tzinfo=UTC)
APPLE = ListedCompany(name="Apple", ticker="AAPL", market="US", sec_id=320193, reports="domestic")
BEZEQ = ListedCompany(name="Bezeq", ticker="BEZQ.TA", market="IL", reports="none")


class Fake:
    source = "Fake"

    def __init__(self) -> None:
        self.answer: tuple[Story, ...] | NewsError = ()

    def about(self, ticker: str, name: str) -> tuple[Story, ...]:
        if isinstance(self.answer, NewsError):
            raise self.answer
        return self.answer


def story(number: int, headline: str = "", published_at: datetime = NOON, url: str = "") -> Story:
    url = url or f"https://example.com/news/{number}"
    return Story(headline or f"Invented story {number}", "Example Wire", url, published_at)


@pytest.fixture
def fake() -> Fake:
    return Fake()


@pytest.fixture
def client(engine: Engine, fake: Fake) -> Iterator[TestClient]:
    migrate(engine)
    with Session(engine) as session, session.begin():
        take_in(session, [APPLE, BEZEQ])
    app = create_app()

    def one_session() -> Iterator[Session]:
        with Session(engine) as one:
            yield one

    app.dependency_overrides[get_session] = one_session
    app.dependency_overrides[get_news] = lambda: fake
    app.dependency_overrides[get_today] = lambda: TODAY
    with TestClient(app, base_url="http://localhost") as one:
        yield one


def refresh(client: TestClient, ticker: str = "AAPL") -> Any:
    answer = client.post(f"/companies/{ticker}/news/refresh")
    assert answer.status_code == 200, answer.text
    return answer.json()["problem"]


def page(client: TestClient, ticker: str = "AAPL") -> Any:
    answer = client.get(f"/companies/{ticker}/news")
    assert answer.status_code == 200, answer.text
    return answer.json()


def headlines(client: TestClient, ticker: str = "AAPL") -> list[str]:
    return [one["headline"] for one in page(client, ticker)["stories"]]


def stored(engine: Engine) -> list[Any]:
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT id, url, headline FROM news ORDER BY url"))
        return [tuple(row) for row in rows]


def test_never_read_and_nothing_found_are_told_apart(client: TestClient) -> None:
    assert page(client) == {"reading": None, "days": 90, "stories": []}
    assert refresh(client) is None
    shown = page(client)
    assert (shown["reading"]["source"], shown["reading"]["problem"]) == ("Fake", None)
    assert shown["reading"]["read_at"] and shown["stories"] == []


def test_the_newest_come_first_with_publisher_time_and_link(client: TestClient, fake: Fake) -> None:
    fake.answer = (story(1, published_at=NOON - timedelta(days=1)), story(2))
    refresh(client)
    assert headlines(client) == ["Invented story 2", "Invented story 1"]
    assert page(client)["stories"][0] == {
        "headline": "Invented story 2",
        "publisher": "Example Wire",
        "url": "https://example.com/news/2",
        "published_at": "2026-12-29T12:00:00Z",
    }
    assert headlines(client, "BEZQ.TA") == []  # each company has its own


def test_only_recent_stories_and_not_too_many(client: TestClient, fake: Fake) -> None:
    oldest = datetime(2026, 10, 1, tzinfo=UTC)  # 90 days before today
    fake.answer = (story(1, published_at=oldest - timedelta(seconds=1)), story(2, "", oldest))
    refresh(client)
    assert headlines(client) == ["Invented story 2"]
    fake.answer = tuple(story(n, published_at=NOON - timedelta(hours=n)) for n in range(25))
    refresh(client)
    shown = headlines(client)
    assert (len(shown), shown[0], shown[-1]) == (20, "Invented story 0", "Invented story 19")


def test_refreshing_twice_stores_nothing_twice(
    client: TestClient, fake: Fake, engine: Engine
) -> None:
    again = story(3, "The same link again", NOON + timedelta(hours=1), story(1).url)
    fake.answer = (story(1), story(2), again)
    assert refresh(client) is None
    before = stored(engine)
    assert [one[2] for one in before] == ["Invented story 1", "Invented story 2"]
    assert refresh(client) is None
    assert stored(engine) == before
    # The publisher corrects a headline, and the source no longer gives the other story.
    fake.answer = (story(1, "A corrected headline"),)
    refresh(client)
    assert [one[2] for one in stored(engine)] == ["A corrected headline", "Invented story 2"]


@pytest.mark.parametrize("problem", ["unreachable", "refused", "odd"])
def test_after_a_failure_the_last_stories_stay(
    client: TestClient, fake: Fake, problem: Any
) -> None:
    fake.answer = NewsError(problem, "no")
    assert refresh(client) == problem
    never = page(client)
    assert (never["reading"]["read_at"], never["reading"]["problem"]) == (None, problem)
    fake.answer = (story(1),)
    assert refresh(client) is None
    before = page(client)
    fake.answer = NewsError(problem, "no")
    assert refresh(client) == problem
    after = page(client)
    assert after["stories"] == before["stories"]
    assert after["reading"]["read_at"] == before["reading"]["read_at"]
    assert after["reading"]["tried_at"] > before["reading"]["tried_at"]
    assert after["reading"]["problem"] == problem


def test_another_source_is_a_new_start(client: TestClient, fake: Fake, engine: Engine) -> None:
    fake.answer = (story(1),)
    refresh(client)
    fake.source = "Another"
    fake.answer = (story(2),)
    refresh(client)
    assert headlines(client) == ["Invented story 2"]
    assert len(stored(engine)) == 2  # nothing was deleted


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "https://evil.example\\.example.com/",
        "javascript://example.com/%0aalert(1)",
        "data:text/html,x",
        "ftp://example.com/a",
        "https://user@example.com/a",
        "/news/1",
        "https:///news",
        "https://example.com/a b",
        "https://example.com/a\n",
    ],
)
def test_the_database_refuses_other_links(
    client: TestClient, fake: Fake, engine: Engine, url: str
) -> None:
    # A reader that forgot the rules. Nothing of its reading is kept.
    fake.answer = (story(1), story(2, url=url))
    assert refresh(client) == "odd"
    assert stored(engine) == []
    with pytest.raises(IntegrityError, match="news_url"), engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO news (company_id, source, headline, publisher, url, published_at,"
                " read_at) SELECT id, 's', 'h', 'p', :url, now(), now() FROM companies LIMIT 1"
            ),
            {"url": url},
        )


@pytest.mark.parametrize(
    "url", ["http://example.com", "HTTPS://example.com:8080/a?b=@c", "https://[::1]/a"]
)
def test_the_database_takes_web_links(client: TestClient, fake: Fake, url: str) -> None:
    fake.answer = (story(1, url=url),)
    assert refresh(client) is None


def test_a_company_that_is_not_on_the_list(client: TestClient) -> None:
    assert client.get("/companies/NONE/news").status_code == 404
    assert client.post("/companies/NONE/news/refresh").status_code == 404
