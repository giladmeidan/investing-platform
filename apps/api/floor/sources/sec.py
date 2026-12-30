"""Reads the SEC's public data about one company: https://data.sec.gov.

The SEC allows 10 requests a second for everything one person runs, and asks to be told who is
asking (sec.gov, "Accessing EDGAR data", read on 30 December 2026). A refusal is never retried.
"""

from __future__ import annotations

import re
from pathlib import Path

from floor.core.settings import Settings
from floor.sources.company_reports import CompanyReports, Reading, SourceError
from floor.sources.sec_answers import reading_of
from floor.sources.web import Web, WebError

SUBMISSIONS = "submissions/CIK{:010d}.json"
FACTS = "api/xbrl/companyfacts/CIK{:010d}.json"


class SecReports:
    source = "SEC"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.web = Web(
            settings.sec_url,
            settings.sec_requests_per_second,
            settings.sec_timeout_seconds,
            settings.sec_max_bytes,
        )

    def read(self, sec_id: int) -> Reading:
        contact = self.settings.sec_contact.strip()
        # A name may stand beside the address. Nothing that could add lines to the request.
        if not re.fullmatch(r"[ -~]*[!-~]@[!-~][ -~]*", contact):
            raise SourceError("no_contact", "SEC_CONTACT is empty or not an email address")
        submissions = self.get(SUBMISSIONS.format(sec_id), contact)
        if submissions is None:
            raise SourceError("unknown_company", f"no company {sec_id}")
        facts = self.get(FACTS.format(sec_id), contact)
        return reading_of(
            sec_id, facts, submissions, self.settings.years_read, self.settings.quarters_read
        )

    def get(self, path: str, contact: str) -> bytes | None:
        """The answer, or None when the SEC has nothing at this address."""
        try:
            return self.web.get(path, f"research-floor {contact}")
        except WebError as error:
            raise SourceError(error.problem, str(error)) from None


class SampleReports:
    """The fake: the same two answers from files, read by the same rules. Never the network."""

    source = "SEC"

    def __init__(self, folder: Path, settings: Settings) -> None:
        self.folder = folder
        self.settings = settings

    def read(self, sec_id: int) -> Reading:
        submissions = self.folder / f"submissions-{sec_id:010d}.json"
        facts = self.folder / f"companyfacts-{sec_id:010d}.json"
        if not submissions.is_file():
            raise SourceError("unknown_company", f"no sample of {sec_id}")
        return reading_of(
            sec_id,
            facts.read_bytes() if facts.is_file() else None,
            submissions.read_bytes(),
            self.settings.years_read,
            self.settings.quarters_read,
        )


def company_reports(settings: Settings) -> CompanyReports:
    if settings.sec_samples:
        return SampleReports(Path(settings.sec_samples), settings)
    return SecReports(settings)
