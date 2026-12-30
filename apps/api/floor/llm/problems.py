"""Everything that can stop a call, and what the owner is told about it."""

from __future__ import annotations

from typing import Literal, get_args

Problem = Literal[
    # We stopped it.
    "no_key",
    "bad_key",
    "unknown_model",
    "month_limit",
    "run_limit",
    # Anthropic did not do it.
    "key_refused",
    "console_limit",
    "no_credit",
    "too_many",
    "bad_request",
    "unreachable",
    # Whether it was done is not known.
    "no_answer",
    "server_error",
    "odd",
    # It was done, and the answer is of no use.
    "refusal",
    "cut_off",
    "wrong_shape",
]

SAID: dict[Problem, str] = {
    "no_key": "AI is off, because there is no key.",
    "bad_key": "AI is off, because the key in .env has a space or a sign that no key has.",
    "unknown_model": "This model is not in the app's price table, so it was not asked.",
    "month_limit": "This month's limit leaves no room for the call, so it was not made.",
    "run_limit": "The limit for one run leaves no room for the call, so it was not made.",
    "key_refused": "Anthropic refused the key. It may be mistyped, expired or switched off.",
    "console_limit": "The spending limit set in the Claude Console is reached.",
    "no_credit": "There is no credit left in the Claude Console, or its payment failed.",
    "too_many": "Anthropic said that we ask too much at once. Try again in a few minutes.",
    "bad_request": "Anthropic did not accept the request. This is a mistake in the app.",
    "unreachable": "Anthropic could not be reached, so nothing was asked.",
    "no_answer": "The answer did not arrive. The call may have been paid for.",
    "server_error": "Anthropic had a fault. The call may have been paid for.",
    "odd": "Something unexpected happened. The call may have been paid for.",
    "refusal": "The model refused to answer.",
    "cut_off": "The answer was longer than allowed and was cut off, so it is not used.",
    "wrong_shape": "The answer did not have the form we asked for, so it is not used.",
}
assert set(SAID) == set(get_args(Problem))


class AiError(Exception):
    """No usable answer. The text is ours: nothing of the request, the answer or the key."""

    def __init__(self, problem: Problem) -> None:
        super().__init__(SAID[problem])
        self.problem = problem
