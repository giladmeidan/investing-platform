"""Reads the SEC's public data about one company: its figures and its list of reports from
https://data.sec.gov, and the reports themselves from the archive on https://www.sec.gov.

The SEC allows 10 requests a second for everything one person runs, and asks to be told who is
asking (sec.gov, "Accessing EDGAR data", read on 30 December 2026). A refusal is never retried.
"""

from __future__ import annotations

import re
from pathlib import Path

from floor.core.settings import Settings
from floor.sources.company_reports import CompanyReports, Reading, ReportText, SourceError
from floor.sources.report_parts import text_of
from floor.sources.sec_answers import reading_of
from floor.sources.web import Pace, Web, WebError

SUBMISSIONS = "submissions/CIK{:010d}.json"
FACTS = "api/xbrl/companyfacts/CIK{:010d}.json"


ARCHIVE = re.compile(
    r"https://www\.sec\.gov/(Archives/edgar/data/\d+/\d{18}/[\w-][\w.-]*\.html?)", re.A
)


def archive_path(url: str) -> str:
    """Only a report's own page in the archive is ever asked for."""
    found = ARCHIVE.fullmatch(url)
    if not found or found[1].endswith("-index.htm"):
        raise SourceError("odd", "the SEC does not say where the report's text is")
    return found[1]


class SecReports:
    source = "SEC"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        # Its limit is for one person, whichever of its addresses is asked. So both share a pace.
        pace = Pace(settings.sec_requests_per_second)
        seconds = settings.sec_timeout_seconds
        self.web = Web(settings.sec_url, pace, seconds, settings.sec_max_bytes)
        self.archive = Web(settings.sec_archive_url, pace, seconds, settings.sec_report_max_bytes)

    def contact(self) -> str:
        contact = self.settings.sec_contact.strip()
        # A name may stand beside the address. Nothing that could add lines to the request.
        if not re.fullmatch(r"[ -~]*[!-~]@[!-~][ -~]*", contact):
            raise SourceError("no_contact", "SEC_CONTACT is empty or not an email address")
        return contact

    def read(self, sec_id: int) -> Reading:
        contact = self.contact()
        submissions = self.get(SUBMISSIONS.format(sec_id), contact)
        if submissions is None:
            raise SourceError("unknown_company", f"no company {sec_id}")
        facts = self.get(FACTS.format(sec_id), contact)
        return reading_of(
            sec_id, facts, submissions, self.settings.years_read, self.settings.quarters_read
        )

    def text(self, form: str, url: str) -> ReportText:
        path = archive_path(url)
        body = self.get(path, self.contact(), self.archive)
        if body is None:
            raise SourceError("odd", f"{path}: the report is not there")
        return text_of(form, body, self.settings.sec_report_read_seconds)

    def get(self, path: str, contact: str, web: Web | None = None) -> bytes | None:
        """The answer, or None when the SEC has nothing at this address."""
        try:
            return (web or self.web).get(path, f"research-floor {contact}")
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

    def text(self, form: str, url: str) -> ReportText:
        sample = self.folder / f"report-{archive_path(url).split('/')[4]}.htm"
        if not sample.is_file():
            raise SourceError("odd", f"no sample {sample.name}")
        return text_of(form, sample.read_bytes())


def company_reports(settings: Settings) -> CompanyReports:
    if settings.sec_samples:
        return SampleReports(Path(settings.sec_samples), settings)
    return SecReports(settings)
