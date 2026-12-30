"""What each model costs. A model that is not here is never called.

Checked on 30 December 2026: platform.claude.com/docs/en/about-claude/pricing
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

MILLION = 1_000_000


@dataclass(frozen=True)
class Price:
    """US dollars for a million tokens."""

    input: Decimal
    output: Decimal


@dataclass(frozen=True)
class Model:
    price: Price
    # Some models charge more for the whole call when its prompt is longer than this.
    long_over: int | None = None
    long_price: Price | None = None

    def cost(self, input_tokens: int, output_tokens: int) -> Decimal:
        price = self.price
        if self.long_price and self.long_over is not None and input_tokens > self.long_over:
            price = self.long_price
        return (input_tokens * price.input + output_tokens * price.output) / MILLION


MODELS = {
    "claude-haiku-5-5": Model(
        Price(Decimal("0.10"), Decimal("0.50")),
        long_over=100_000,
        long_price=Price(Decimal("0.50"), Decimal("2.50")),
    ),
    "claude-sonnet-5-6": Model(Price(Decimal("2"), Decimal("10"))),
}
