"""Answers in Anthropic's form, written by hand, and a network that gives them."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, Literal

import httpx2
from pydantic import BaseModel, SecretStr

from floor.llm.claude import Claude
from floor.llm.model import Question

# It looks like a key to our code, and not to a scan for real ones.
PLANTED = "planted-key-that-must-never-show"
HAIKU, SONNET = "claude-haiku-5-5", "claude-sonnet-5-6"

type Handler = Callable[[httpx2.Request], httpx2.Response]


class Word(BaseModel):
    word: Literal["ready"]


def question(model: str = HAIKU, max_tokens: int = 1000) -> Question[Word]:
    return Question(
        agent="tester",
        model=model,
        system="A test.",
        prompt="A secret prompt",
        shape=Word,
        max_tokens=max_tokens,
    )


def message(
    stop: str = "end_turn",
    text: str | None = '{"word": "ready"}',
    input_tokens: object = 100,
    output_tokens: object = 50,
    **usage: Any,
) -> httpx2.Response:
    content: list[dict[str, Any]] = [{"type": "thinking", "thinking": "", "signature": "x"}]
    if text is not None:
        content.append({"type": "text", "text": text})
    counted = {"input_tokens": input_tokens, "output_tokens": output_tokens, **usage}
    body = {"id": "msg_1", "type": "message", "role": "assistant", "model": HAIKU}
    return httpx2.Response(
        200, json={**body, "content": content, "stop_reason": stop, "usage": counted}
    )


def failure(status: int, kind: str, words: str, code: str | None = None) -> httpx2.Response:
    error: dict[str, Any] = {"type": kind, "message": words}
    if code:
        error["details"] = {"error_code": code}
    body = {"type": "error", "error": error, "request_id": "req_1"}
    return httpx2.Response(status, json=body, headers={"request-id": "req_1"})


class Network(httpx2.BaseTransport):
    """Counts every question as `counted` tokens, and answers a call with `answer`."""

    def __init__(self, answer: httpx2.Response | Exception | Handler, counted: int = 100) -> None:
        self.answer, self.counted = answer, counted
        self.asked: list[httpx2.Request] = []

    def handle_request(self, request: httpx2.Request) -> httpx2.Response:
        self.asked.append(request)
        if request.url.path == "/v1/messages/count_tokens":
            return httpx2.Response(200, json={"input_tokens": self.counted})
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer if isinstance(self.answer, httpx2.Response) else self.answer(request)

    @property
    def paid(self) -> list[Any]:
        """The bodies of the calls that cost money."""
        return [json.loads(one.content) for one in self.asked if one.url.path == "/v1/messages"]


def claude(network: httpx2.BaseTransport, key: str = PLANTED) -> Claude:
    return Claude(SecretStr(key), "https://api.anthropic.com", 5, network)
