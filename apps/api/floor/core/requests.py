"""Around every request: a number, one log line, and only host names of this computer."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response

from floor.core.errors import answer
from floor.core.logs import request_id

log = logging.getLogger("floor.request")


def host_name(header: str) -> str:
    """The name in a Host header, without the port."""
    return header.rsplit(":", 1)[0].lower() if ":" in header else header.lower()


def add_request_handling(app: FastAPI, allowed_hosts: frozenset[str]) -> None:
    @app.middleware("http")
    async def handle(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        number = uuid.uuid4().hex[:12]
        token = request_id.set(number)
        started = time.perf_counter()
        try:
            # A web page the owner visits could point its own name at this computer (ADR-005).
            if host_name(request.headers.get("host", "")) not in allowed_hosts:
                response: Response = answer(
                    400, "foreign_host", "This address is not one of this app's own."
                )
            elif request.method not in ("GET", "HEAD") and "origin" in request.headers:
                # Only the web app's server changes anything here. A browser always names the page.
                response = answer(403, "foreign_page", "Pages cannot change anything here.")
            else:
                try:
                    response = await call_next(request)
                except Exception:
                    log.exception("unexpected error")
                    response = answer(500, "unexpected", "Something went wrong in the API.")
            response.headers["X-Request-ID"] = number
            fields = {
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "ms": round((time.perf_counter() - started) * 1000),
            }
            log.info("request", extra={"fields": fields})
            return response
        finally:
            request_id.reset(token)
