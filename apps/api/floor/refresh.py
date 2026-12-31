"""`make refresh`: reads the reports, announcements, prices and news of every company on the
list, one by one.

It asks the running API to do it, so that one process keeps the pace of all requests.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

API = "http://127.0.0.1:8000"  # inside the API's own container
WAIT_SECONDS = 120

SAID: dict[str | None, str] = {
    None: "updated",
    "unreachable": "the SEC did not answer in time",
    "refused": "the SEC refused",
    "no_contact": "SEC_CONTACT in .env is empty",
    "unknown_company": "the SEC has no company with this sec_id; correct it in your list",
    "odd": "the SEC's answer could not be used",
}
NO_CONTACT = (
    "The SEC asks who is reading. Add a line to the file .env, with an email address you are\n"
    "happy to send to the SEC, then run make start and make refresh:\n"
    "  SEC_CONTACT=<your address>"
)

SAID_OF_PRICES: dict[str | None, str] = {
    None: "updated",
    "unreachable": "Yahoo did not answer in time",
    "refused": "Yahoo refused",
    "unknown_ticker": "Yahoo has no prices under this ticker",
    "odd": "Yahoo's answer could not be used",
}

SAID_OF_NEWS: dict[str | None, str] = {
    None: "updated",
    "unreachable": "Yahoo did not answer in time",
    "refused": "Yahoo refused",
    "unknown_ticker": "Yahoo has no news under this ticker",
    "odd": "Yahoo's answer could not be used",
}

# After these the next question would only meet the same.
STOPS = ("refused", "unreachable", "no_contact")

type Ask = Callable[[str, str], Any]  # method and path; gives the API's answer


def refresh_all(ask: Ask) -> bool:
    """Prints what happened to each company. True when all of it worked."""
    companies = ask("GET", "/companies")
    # A problem with one source never stops the others.
    reports = refresh_reports(ask, companies)
    prices = refresh_prices(ask, companies)
    news = refresh_news(ask, companies)
    return reports and prices and news


def refresh_reports(ask: Ask, companies: list[Any]) -> bool:
    good = True
    for company in companies:
        ticker = company["ticker"]
        if company["reports"] == "none":
            print(f"{ticker}: limited, it files no reports with the SEC")
            continue
        problem = ask("POST", f"/companies/{quote(ticker, safe='')}/refresh")["problem"]
        if problem == "no_contact":
            print(NO_CONTACT)
            return False
        print(f"{ticker}: {SAID[problem]}{'' if problem is None else '; the last figures stay'}")
        good = good and problem is None
        if problem != "refused":
            problem = ask("POST", f"/companies/{quote(ticker, safe='')}/texts/refresh")["problem"]
            stay = "" if problem is None else "; the last text stays"
            print(f"{ticker} report text: {SAID[problem]}{stay}")
            good = good and problem is None
        if problem != "refused":
            problem = refresh_announcements(ask, ticker)
            good = good and problem is None
        if problem == "refused":
            print("Stopped, so that the SEC is not asked again. Try later.")
            return False
    return good


def refresh_announcements(ask: Ask, ticker: str) -> str | None:
    """A first reading can take several goes. One that brings nothing is the last."""
    read = 0
    while True:
        answer = ask("POST", f"/companies/{quote(ticker, safe='')}/announcements/refresh")
        problem: str | None = answer["problem"]
        read += answer["read"]
        if answer["left"] == 0 or answer["read"] == 0 or problem in STOPS:
            break
    left = f", {answer['left']} still without their text" if answer["left"] else ""
    stay = "" if problem is None else "; what was read before stays"
    print(f"{ticker} announcements: {SAID[problem]}, {read} new{left}{stay}")
    return problem


def refresh_prices(ask: Ask, companies: list[Any]) -> bool:
    good = True
    paths = [
        (f"{one['ticker']} prices", f"/companies/{quote(one['ticker'], safe='')}/prices")
        for one in companies
    ]
    common = [("Dollar in shekels", "/dollar"), ("S&P 500 and TA-125", "/indexes")]
    for name, path in [*common, *paths]:
        problem = ask("POST", f"{path}/refresh")["problem"]
        stay = "" if problem is None else "; the last ones stay"
        print(f"{name}: {SAID_OF_PRICES[problem]}{stay}")
        good = good and problem is None
    return good


def refresh_news(ask: Ask, companies: list[Any]) -> bool:
    good = True
    for company in companies:
        ticker = company["ticker"]
        problem = ask("POST", f"/companies/{quote(ticker, safe='')}/news/refresh")["problem"]
        stay = "" if problem is None else "; the last ones stay"
        print(f"{ticker} news: {SAID_OF_NEWS[problem]}{stay}")
        good = good and problem is None
    return good


def ask_api(method: str, path: str) -> Any:
    request = urllib.request.Request(API + path, method=method)
    # This computer only, so never through a proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=WAIT_SECONDS) as answer:
        return json.load(answer)


def main() -> int:
    try:
        return 0 if refresh_all(ask_api) else 1
    except urllib.error.HTTPError as error:
        message = json.load(error)["error"]["message"]
        print(f"Stopped: {message}", file=sys.stderr)
    except OSError as error:
        print(f"Stopped: the app's API is not answering ({error})", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
