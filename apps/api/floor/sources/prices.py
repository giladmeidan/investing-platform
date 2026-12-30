"""What the floor needs to know about the price of a share, whoever publishes it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal, Protocol

# Tel Aviv prices come in agorot. A reader gives them in shekels.
Currency = Literal["USD", "ILS"]
# unreachable: slow or away. refused: it said no. unknown_ticker: it has no prices under this
# ticker. odd: an answer we cannot trust.
PriceProblem = Literal["unreachable", "refused", "unknown_ticker", "odd"]


@dataclass(frozen=True)
class Close:
    """The last price of one day on which the market was open."""

    day: date
    value: Decimal


@dataclass(frozen=True)
class History:
    name: str  # the name the source has for this share
    currency: Currency
    # Oldest first, adjusted for splits, so the last one is the real price. Not for dividends.
    closes: tuple[Close, ...]
    splits: tuple[tuple[date, float], ...]  # the day, and the new shares for one old
    # The source has older prices than the first one here, but in another unit, or
    # from before a split that it has not worked into them.
    cut: bool


class PriceError(Exception):
    """Nothing usable was read. `detail` is for the log."""

    def __init__(self, problem: PriceProblem, detail: str) -> None:
        super().__init__(f"{problem}: {detail}")
        self.problem = problem


class Prices(Protocol):
    source: str

    def share(self, ticker: str) -> History:
        """Five years of daily prices at once, or PriceError. Never a part."""
        ...

    def dollar(self) -> History:
        """The same for one US dollar, in shekels."""
        ...
