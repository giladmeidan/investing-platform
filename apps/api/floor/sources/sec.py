"""Reads the SEC's public data about one company: https://data.sec.gov.

The SEC allows 10 requests a second for everything one person runs, and asks to be told who is
asking (sec.gov, "Accessing EDGAR data", read on 30 December 2026). A refusal is never retried.
"""

from __future__ import annotations

import gzip
import http.client
import io
import logging
import re
import threading
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path
from typing import Any

from floor.core.settings import Settings
from floor.sources.company_reports import CompanyReports, Reading, SourceError
from floor.sources.sec_answers import reading_of

log = logging.getLogger("floor.sources.sec")

SUBMISSIONS = "submissions/CIK{:010d}.json"
FACTS = "api/xbrl/companyfacts/CIK{:010d}.json"
CHUNK = 64 * 1024


class NoRedirects(urllib.request.HTTPRedirectHandler):
    """The contact address goes to the SEC and nowhere else."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


class Pace:
    """At least this long between two requests, whoever asks. It holds within one process, so
    only the API asks the SEC: `make refresh` goes through it."""

    def __init__(self, per_second: float) -> None:
        self.gap = 1 / per_second
        self.lock = threading.Lock()
        self.next = 0.0

    def wait(self) -> None:
        with self.lock:
            now = time.monotonic()
            at = max(now, self.next)
            self.next = at + self.gap
        time.sleep(at - now)


class SecReports:
    source = "SEC"

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.pace = Pace(settings.sec_requests_per_second)
        self.opener = urllib.request.build_opener(NoRedirects)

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
        request = urllib.request.Request(
            f"{self.settings.sec_url}/{path}",
            headers={"User-Agent": f"research-floor {contact}", "Accept-Encoding": "gzip"},
        )
        self.pace.wait()
        seconds = self.settings.sec_timeout_seconds
        until = time.monotonic() + seconds
        try:
            with self.opener.open(request, timeout=seconds) as answer:
                body = self.body(answer, until, path)
                if answer.headers.get("Content-Encoding") == "gzip":
                    unpacked = gzip.GzipFile(fileobj=io.BytesIO(body))
                    body = unpacked.read(self.settings.sec_max_bytes + 1)
        except urllib.error.HTTPError as error:
            error.close()
            if error.code == 404:
                return None
            if error.code in (403, 429):
                raise SourceError("refused", f"{path}: status {error.code}") from None
            problem_is_theirs = error.code >= 500
            raise SourceError(
                "unreachable" if problem_is_theirs else "odd", f"{path}: status {error.code}"
            ) from None
        except (gzip.BadGzipFile, zlib.error, EOFError, http.client.HTTPException) as error:
            raise SourceError("odd", f"{path}: broken answer, {type(error).__name__}") from None
        except OSError as error:  # timeouts, no network, no such host
            raise SourceError("unreachable", f"{path}: {type(error).__name__}") from None
        if len(body) > self.settings.sec_max_bytes:
            raise SourceError("odd", f"{path}: too large")
        return body

    def body(self, answer: http.client.HTTPResponse, until: float, path: str) -> bytes:
        """All of it, within the time and size allowed."""
        parts = io.BytesIO()
        while chunk := answer.read1(CHUNK):
            parts.write(chunk)
            if time.monotonic() > until:
                raise SourceError("unreachable", f"{path}: too slow")
            if parts.tell() > self.settings.sec_max_bytes:
                raise SourceError("odd", f"{path}: too large")
        if answer.length:
            raise SourceError("odd", f"{path}: ended too early")
        return parts.getvalue()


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
