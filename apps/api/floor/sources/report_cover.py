"""What the first page of a report says about the company's shares: the sign and the name of each
one on an exchange, and how many shares there are.

The SEC wants these marked in the page's code (`dei:`), so nothing has to be guessed from words.
What is not marked is not there. Pure: no network, no database.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from html import unescape
from typing import Literal

from floor.sources.company_reports import Cover, Security

# A marked word or number. The lengths keep an odd page from taking long.
MARKED = re.compile(
    r"<ix:non(?:numeric|fraction)\s([^<>]{0,2000}?\bdei:"
    r"(TradingSymbol|Security12bTitle|EntityCommonStockSharesOutstanding)\b[^<>]{0,2000})>"
    r"(.{0,3000}?)</ix:non(?:numeric|fraction)\s*>",
    re.IGNORECASE | re.DOTALL,
)
CONTEXT = re.compile(r"""\bcontextref\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
SCALE = re.compile(r"""\bscale\s*=\s*["'](\d{1,2})["']""", re.IGNORECASE)
TAG = re.compile(r"<[^<>]*>")
NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+|\d+")
MOST_CHARACTERS = 300


def cover_of(body: bytes) -> Cover:
    symbols: dict[str, str] = {}
    titles: dict[str, str] = {}
    counts: dict[str, Decimal | None] = {}
    for attributes, name, content in MARKED.findall(body.decode("utf-8", "replace")):
        context = CONTEXT.search(attributes)
        if context is None:
            continue
        text = " ".join(unescape(TAG.sub(" ", content)).split())
        if name.lower() == "tradingsymbol":
            symbols.setdefault(context[1], text)
        elif name.lower() == "security12btitle":
            titles.setdefault(context[1], text)
        else:
            scale = SCALE.search(attributes)
            counts.setdefault(context[1], number(text, int(scale[1]) if scale else 0))
    # A name and its sign are marked as belonging together.
    securities = tuple(
        Security(symbols[key][:MOST_CHARACTERS], title[:MOST_CHARACTERS])
        for key, title in titles.items()
        if symbols.get(key)
    )
    known = [count for count in counts.values() if count is not None]
    whole = len(known) == len(counts) > 0
    return Cover(securities, sum(known, Decimal(0)) if whole else None)


def number(text: str, scale: int) -> Decimal | None:
    if not NUMBER.fullmatch(text):
        return None
    try:
        return Decimal(text.replace(",", "")).scaleb(scale)
    except InvalidOperation:
        return None


# --- What a share stands for

A_SHARE = re.compile(
    r"\b(?:common|ordinary|capital|registered)\s+(?:stock|shares?|units?)\b"
    r"|\bclass\s+[a-z]\s+(?:stock|shares?)\b",
    re.IGNORECASE,
)
# In front of the words above, these make another thing of it.
NOT_A_SHARE = re.compile(
    r"\b(?:preferred|preference|warrants?|rights?|units?|notes?|bonds?|debentures?)\b",
    re.IGNORECASE,
)
DEPOSITARY = re.compile(r"\bdeposit[ao]ry\b|\bAD[SR]s?\b", re.IGNORECASE)
PART = r"half|halves|thirds?|quarters?|fourths?|fifths?|eighths?|tenths?|\w*(?:tieth|dredth)s?|of"
FOR_ONE = re.compile(
    r"\brepresent(?:s|ing)?\s+(?:one|1)\b(?!\s*[-\u2010-\u2015/.,\d])\s*(?:\((?:one|1)\)\s*)?"
    rf"(?:(?!(?:{PART})\b)[\w-]+,?\s+){{0,5}}?(?:shares?|stock)\b",
    re.IGNORECASE,
)

Stands = Literal["one", "several", "unknown"]


def is_share(title: str) -> bool:
    found = A_SHARE.search(title)
    return found is not None and not NOT_A_SHARE.search(title[: found.start()])


def stands_for(title: str) -> Stands:
    """How many of the company's own shares one of these is."""
    if DEPOSITARY.search(title):
        if FOR_ONE.search(title):
            return "one"
        return "several" if re.search(r"\brepresent", title, re.IGNORECASE) else "unknown"
    return "one" if is_share(title) else "unknown"


def bare(symbol: str) -> str:
    """BRK.B, BRK-B and BRK/B are one sign."""
    return re.sub(r"[^A-Z0-9]", "", symbol.upper())


def share_of(ticker: str, securities: tuple[Security, ...]) -> Stands:
    """What one share under this ticker stands for, by the report's own words. A share in Tel
    Aviv has the same sign with .TA behind it."""
    sign = bare(ticker.removesuffix(".TA"))
    found = {stands_for(one.title) for one in securities if bare(one.symbol) == sign}
    if len(found) != 1:
        return "unknown"
    return found.pop()


def kinds_of(securities: tuple[Security, ...]) -> int:
    """How many kinds of the company's own shares are on an exchange, such as class A and B."""
    return len(
        {
            one.title.lower()
            for one in securities
            if is_share(one.title) and not DEPOSITARY.search(one.title)
        }
    )
