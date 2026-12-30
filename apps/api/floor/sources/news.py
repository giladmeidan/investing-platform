"""What the floor needs to know about what was written of a company, whoever publishes it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

# unreachable: slow or away. refused: it said no. unknown_ticker: it does not know this ticker.
# odd: an answer we cannot trust.
NewsProblem = Literal["unreachable", "refused", "unknown_ticker", "odd"]


@dataclass(frozen=True)
class Story:
    """What we keep of an article: never its text. Every word of it is from outside."""

    headline: str
    publisher: str
    url: str
    published_at: datetime  # in UTC


class NewsError(Exception):
    """Nothing usable was read. `detail` is for the log."""

    def __init__(self, problem: NewsProblem, detail: str) -> None:
        super().__init__(f"{problem}: {detail}")
        self.problem = problem


class News(Protocol):
    source: str

    def about(self, ticker: str, name: str) -> tuple[Story, ...]:
        """The latest stories, each passed by sources/news_rules.py, or NewsError. None at all
        is a good answer."""
        ...
