"""Real answers, kept for the tests (ADR-003).

They are taken between the SDK and the network, so that a replay goes through all our own code.
Only the bodies are kept. The key is in a header, so it never gets into a recording.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

import httpx2


class MissingRecording(BaseException):
    """Not an `Exception`, so that no code takes it for a failed call and goes on."""


def name_of(request: httpx2.Request) -> str:
    """The same question has the same name. Any change in it needs a new recording."""
    asked = json.dumps(json.loads(request.content), sort_keys=True)
    return f"{request.url.path} {hashlib.sha256(asked.encode()).hexdigest()[:16]}"


class Recorder(httpx2.BaseTransport):
    """Passes everything on to the real network, and keeps the good answers."""

    def __init__(self, inner: httpx2.BaseTransport) -> None:
        self._inner = inner
        self.kept: dict[str, Any] = {}

    def handle_request(self, request: httpx2.Request) -> httpx2.Response:
        response = self._inner.handle_request(request)
        body = response.read()
        if response.status_code == 200:
            self.kept[name_of(request)] = json.loads(body)
        headers = [
            (name, value)
            for name, value in response.headers.multi_items()
            if name not in ("content-encoding", "content-length", "transfer-encoding")
        ]
        return httpx2.Response(response.status_code, headers=headers, content=body)


class Replay(httpx2.BaseTransport):
    """Answers from recordings only. What is not there fails the test."""

    def __init__(self, recordings: dict[str, Any]) -> None:
        self._recordings = recordings

    def handle_request(self, request: httpx2.Request) -> httpx2.Response:
        name = name_of(request)
        if name not in self._recordings:
            raise MissingRecording(f"no recording of {name}. A changed question needs a new one")
        return httpx2.Response(200, json=self._recordings[name])
