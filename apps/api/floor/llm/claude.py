"""The real model, through the Anthropic SDK. The only file that uses it."""

from __future__ import annotations

from typing import Any

import anthropic
import httpx2
from anthropic.types import Message
from pydantic import BaseModel, SecretStr

from floor.llm.model import ModelError, Question, Reply
from floor.llm.problems import Problem

# Failures from before the request left this computer.
NEVER_LEFT = (httpx2.ConnectError, httpx2.ConnectTimeout, httpx2.PoolTimeout)

# Errors that Anthropic gives before a model starts. Any other one may have been paid for.
NOT_STARTED = (400, 401, 402, 403, 404, 413, 429)
CLOSED = (408, 499, 504)  # it took too long, or the connection was closed

STOPPED: dict[str | None, Problem | None] = {
    "end_turn": None,
    "refusal": "refusal",
    "max_tokens": "cut_off",
    "model_context_window_exceeded": "cut_off",
    "schema_enforcement_failed": "wrong_shape",
}


class Claude:
    source = "Anthropic"

    def __init__(
        self,
        key: SecretStr,
        url: str,
        timeout_seconds: float,
        transport: httpx2.BaseTransport | None = None,
    ) -> None:
        # Only when there is one: even a `None` turns off the SDK's own transport, which keeps
        # the line open during a long answer.
        given: dict[str, Any] = {"transport": transport} if transport else {}
        self._client = anthropic.Anthropic(
            api_key=key.get_secret_value(),
            base_url=url,
            timeout=timeout_seconds,
            # Every try has its own place in the ledger, so the SDK never tries again by itself.
            max_retries=0,
            # Nor does it follow a redirect, which would send the question once more.
            http_client=anthropic.DefaultHttpxClient(follow_redirects=False, **given),
        )

    def count[S: BaseModel](self, question: Question[S]) -> int:
        try:
            answer = self._client.messages.count_tokens(**self._asked(question))
            return tokens(answer.input_tokens)
        except Exception as error:
            raise problem_of(error) from None

    def send[S: BaseModel](self, question: Question[S]) -> Reply:
        try:
            answer = self._client.messages.create(
                **self._asked(question),
                max_tokens=question.max_tokens,
                # The price table is for this one. A workspace can have a dearer one as its own.
                inference_geo="global",
            )
            # Inside, because the SDK also hands on an answer that is not a message at all.
            return reply_of(answer)
        except Exception as error:
            raise problem_of(error) from None

    @staticmethod
    def _asked(question: Question[Any]) -> dict[str, Any]:
        schema = anthropic.transform_schema(question.shape)
        return {
            "model": question.model,
            "system": question.system,
            "messages": [{"role": "user", "content": question.prompt}],
            "output_config": {
                "effort": question.effort,
                "format": {"type": "json_schema", "schema": schema},
            },
        }


def tokens(number: object) -> int:
    """The SDK checks no types, and a wrong number here would be a wrong cost."""
    if type(number) is not int or number < 0:
        raise ValueError("not a number of tokens")
    return number


def reply_of(message: Message) -> Reply:
    usage = message.usage
    if usage.cache_creation_input_tokens or usage.cache_read_input_tokens:
        # We never ask for the cache, and have no price for it.
        raise ValueError("tokens of a cache")
    problem = STOPPED.get(message.stop_reason, "odd")
    texts = [block.text for block in message.content if block.type == "text"]
    if problem is None and not texts:
        problem = "wrong_shape"
    return Reply(
        text=texts[-1] if texts else "",
        input_tokens=tokens(usage.input_tokens),
        output_tokens=tokens(usage.output_tokens),
        problem=problem,
    )


def problem_of(error: Exception) -> ModelError:
    """The error in our words. The SDK's own text stays out, because it can hold what was sent."""
    detail = type(error).__name__
    if isinstance(error, anthropic.APIConnectionError):
        if isinstance(error.__cause__, NEVER_LEFT):
            return ModelError("unreachable", paid=False, detail=detail)
        return ModelError("no_answer", paid=True, detail=detail)
    if not isinstance(error, anthropic.APIStatusError):
        return ModelError("odd", paid=True, detail=detail)
    status = error.status_code
    detail += f", status {status}, request {error.request_id}"
    if status not in NOT_STARTED:
        problem: Problem = "server_error" if status >= 500 else "odd"
        return ModelError("no_answer" if status in CLOSED else problem, paid=True, detail=detail)
    return ModelError(refused_because(error), paid=False, detail=detail)


def refused_because(error: anthropic.APIStatusError) -> Problem:
    if isinstance(error, anthropic.EnforcedSpendLimitReachedError):
        return "console_limit"
    if error.status_code == 429:
        return "too_many"
    if error.status_code in (401, 403):
        return "key_refused"
    if error.status_code == 402:
        return "no_credit"
    # These two come as an ordinary 400 without a code, so only the words tell them apart.
    if "You have reached your specified" in str(error.body):
        return "console_limit"
    if "credit balance is too low" in str(error.body):
        return "no_credit"
    return "bad_request"
