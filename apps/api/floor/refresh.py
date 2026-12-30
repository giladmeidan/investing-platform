"""`make refresh`: reads the reports of every company on the list, one after the other.

It asks the running API to do it, so that one process keeps the pace of all requests to the SEC.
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
    "unknown_company": "the SEC has no company with this sec_id; correct it in your list",
    "odd": "the SEC's answer could not be used",
}
NO_CONTACT = (
    "The SEC asks who is reading. Add a line to the file .env, with an email address you are\n"
    "happy to send to the SEC, then run make start and make refresh:\n"
    "  SEC_CONTACT=<your address>"
)

type Ask = Callable[[str, str], Any]  # method and path; gives the API's answer


def refresh_all(ask: Ask) -> bool:
    """Prints one line per company. True when all of them worked."""
    good = True
    for company in ask("GET", "/companies"):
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
        if problem == "refused":
            print("Stopped, so that the SEC is not asked again. Try later.")
            return False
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
