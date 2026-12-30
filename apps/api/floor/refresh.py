"""`make refresh`: reads the reports of every company on the list, one after the other."""

from __future__ import annotations

import sys

from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from floor.companies import reading, store
from floor.core.database import get_engine
from floor.core.logs import set_up_logs
from floor.core.settings import get_settings
from floor.sources.company_reports import CompanyReports, Problem
from floor.sources.sec import company_reports

SAID: dict[Problem | None, str] = {
    None: "updated",
    "no_contact": "not read",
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


def refresh_all(session: Session, source: CompanyReports) -> bool:
    """Prints one line per company. True when all of them worked."""
    good = True
    for company in list(store.shown(session)):
        ticker = company.ticker
        if company.sec_id is None:
            print(f"{ticker}: limited, it files no reports with the SEC")
            continue
        problem = reading.refresh(session, company, source)
        if problem == "no_contact":
            print(NO_CONTACT)
            return False
        print(f"{ticker}: {SAID[problem]}{'' if problem is None else '; the last figures stay'}")
        good = good and problem is None
        if problem == "refused":
            print("Stopped, so that the SEC is not asked again. Try later.")
            return False
    return good


def main() -> int:
    settings = get_settings()
    set_up_logs("ERROR")  # the lines above are for a person
    try:
        with Session(get_engine()) as session:
            return 0 if refresh_all(session, company_reports(settings)) else 1
    except OperationalError as error:
        print(f"The database is not answering: {error.orig}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
