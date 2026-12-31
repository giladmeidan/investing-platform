"""Reads a company's announcements from the SEC (forms 8-K and 6-K), and the fake for the tests."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Protocol

from floor.core.settings import Settings
from floor.sources.announcements import Announcements, Document, Filing
from floor.sources.company_reports import CompanyReports, SourceError
from floor.sources.filings import (
    Listed,
    document_of,
    documents_in,
    filings_of,
    is_page,
    refuse_page_of_the_site,
    url_in,
)
from floor.sources.sec import SUBMISSIONS, SecReports


class Files(Protocol):
    """Where the pages come from. None: there is nothing at this address."""

    def submissions(self, sec_id: int) -> bytes | None: ...

    def page(self, url: str) -> bytes | None: ...


class SecFiles:
    """Through the reader of the reports: the SEC's limit counts everything that one person asks,
    so there is one pace for both."""

    def __init__(self, reports: SecReports) -> None:
        self.reports = reports

    def submissions(self, sec_id: int) -> bytes | None:
        return self.reports.get(SUBMISSIONS.format(sec_id), self.reports.contact())

    def page(self, url: str) -> bytes | None:
        reports = self.reports
        path = url.removeprefix("https://www.sec.gov/")
        return reports.get(path, reports.contact(), reports.archive)


class SecAnnouncements:
    source = "SEC"

    def __init__(self, files: Files, settings: Settings) -> None:
        self.files = files
        self.settings = settings

    def listed(self, sec_id: int, since: date) -> tuple[Filing, ...]:
        submissions = self.files.submissions(sec_id)
        if submissions is None:
            raise SourceError("unknown_company", f"no company {sec_id}")
        refuse_page_of_the_site(submissions, "submissions")
        return filings_of(sec_id, submissions, since)

    def text(self, sec_id: int, filing: Filing) -> tuple[Document, ...]:
        index = self.files.page(url_in(sec_id, filing.number))
        if index is None:
            raise SourceError("odd", f"{filing.number}: the list of its pages is not there")
        refuse_page_of_the_site(index, filing.number)
        found: list[Document] = []
        first = 1
        for listed in documents_in(index, filing.number, filing.form):
            document = self.document(sec_id, filing.number, listed, first)
            first += len(document.passages)
            found.append(document)
        return tuple(found)

    def document(self, sec_id: int, number: str, listed: Listed, first: int) -> Document:
        settings, url = self.settings, url_in(sec_id, number, listed.name)
        if not is_page(listed.name):
            return Document(listed.kind, listed.description, url, "format")
        if listed.size is not None and listed.size > settings.announcement_max_bytes:
            return Document(listed.kind, listed.description, url, "large")
        body = self.files.page(url)
        if body is None:
            raise SourceError("odd", f"{number}: {listed.name} is not there")
        refuse_page_of_the_site(body, number)
        if len(body) > settings.announcement_max_bytes:  # the list said less, or nothing
            return Document(listed.kind, listed.description, url, "large")
        return document_of(
            *(listed, url, body, first),
            settings.sec_report_read_seconds,
            settings.announcement_least_characters,
        )


class SampleFiles:
    """The fake: the same answers from files. Never the network."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def submissions(self, sec_id: int) -> bytes | None:
        return self.read(f"submissions-{sec_id:010d}.json")

    def page(self, url: str) -> bytes | None:
        *_, folder, name = url.split("/")
        is_index = name.endswith("-index.htm")
        return self.read(f"announcement-{folder}-{'index.htm' if is_index else name}")

    def read(self, name: str) -> bytes | None:
        file = self.folder / name
        return file.read_bytes() if file.is_file() else None


class SampleAnnouncements(SecAnnouncements):
    """Only the last months count, and the samples get older. So the newest is always from two
    days ago, and the others keep their distance to it."""

    def listed(self, sec_id: int, since: date) -> tuple[Filing, ...]:
        found = super().listed(sec_id, date.min)
        if not found:
            return ()
        late = datetime.now(UTC).date() - timedelta(days=2) - found[0].filed_on
        moved = [replace(one, filed_on=one.filed_on + late) for one in found]
        return tuple(one for one in moved if one.filed_on >= since)


def announcements(settings: Settings, reports: CompanyReports) -> Announcements:
    if isinstance(reports, SecReports):
        return SecAnnouncements(SecFiles(reports), settings)
    return SampleAnnouncements(SampleFiles(Path(settings.sec_samples)), settings)
