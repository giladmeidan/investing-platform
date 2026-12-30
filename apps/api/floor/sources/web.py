"""One careful way to ask outside: paced, with limits on time and size, never repeated."""

from __future__ import annotations

import gzip
import http.client
import io
import threading
import time
import urllib.error
import urllib.request
import zlib
from typing import Any, Literal

CHUNK = 64 * 1024

# unreachable: slow or away. refused: it said no. odd: an answer we cannot trust.
WebProblem = Literal["unreachable", "refused", "odd"]


class WebError(Exception):
    """Nothing usable came. `detail` is for the log and never holds a header we sent."""

    def __init__(self, problem: WebProblem, detail: str) -> None:
        super().__init__(detail)
        self.problem = problem


class NoRedirects(urllib.request.HTTPRedirectHandler):
    """What we send goes to the address we asked and nowhere else."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


class Pace:
    """At least this long between two requests, whoever asks. It holds within one process, so
    only the API asks outside: `make refresh` goes through it."""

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


class Web:
    def __init__(self, url: str, per_second: float, seconds: float, max_bytes: int) -> None:
        self.url = url
        self.seconds = seconds
        self.max_bytes = max_bytes
        self.pace = Pace(per_second)
        self.opener = urllib.request.build_opener(NoRedirects)

    def get(self, path: str, user_agent: str) -> bytes | None:
        """The answer, or None when there is nothing at this address."""
        request = urllib.request.Request(
            f"{self.url}/{path}", headers={"User-Agent": user_agent, "Accept-Encoding": "gzip"}
        )
        self.pace.wait()
        until = time.monotonic() + self.seconds
        try:
            with self.opener.open(request, timeout=self.seconds) as answer:
                body = self.body(answer, until, path)
                if answer.headers.get("Content-Encoding") == "gzip":
                    unpacked = gzip.GzipFile(fileobj=io.BytesIO(body))
                    body = unpacked.read(self.max_bytes + 1)
        except urllib.error.HTTPError as error:
            error.close()
            if error.code == 404:
                return None
            if error.code in (403, 429):
                raise WebError("refused", f"{path}: status {error.code}") from None
            problem_is_theirs = error.code >= 500
            raise WebError(
                "unreachable" if problem_is_theirs else "odd", f"{path}: status {error.code}"
            ) from None
        except (gzip.BadGzipFile, zlib.error, EOFError, http.client.HTTPException) as error:
            raise WebError("odd", f"{path}: broken answer, {type(error).__name__}") from None
        except OSError as error:  # timeouts, no network, no such host
            raise WebError("unreachable", f"{path}: {type(error).__name__}") from None
        if len(body) > self.max_bytes:
            raise WebError("odd", f"{path}: too large")
        return body

    def body(self, answer: http.client.HTTPResponse, until: float, path: str) -> bytes:
        """All of it, within the time and size allowed."""
        parts = io.BytesIO()
        while chunk := answer.read1(CHUNK):
            parts.write(chunk)
            if time.monotonic() > until:
                raise WebError("unreachable", f"{path}: too slow")
            if parts.tell() > self.max_bytes:
                raise WebError("odd", f"{path}: too large")
        if answer.length:
            raise WebError("odd", f"{path}: ended too early")
        return parts.getvalue()
