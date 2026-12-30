"""The only way to ask a model anything: the limit first, then the call, then its real cost."""

from __future__ import annotations

import logging
from decimal import Decimal
from typing import Any

import httpx2
from pydantic import BaseModel, ValidationError
from sqlalchemy import Engine

from floor.core.settings import Settings
from floor.llm.claude import Claude
from floor.llm.invented import InventedModel
from floor.llm.ledger import Ledger, Run, State, limits_of
from floor.llm.model import Model, ModelError, Question
from floor.llm.prices import MODELS
from floor.llm.problems import AiError, Problem

log = logging.getLogger("floor.llm")


def off_because(settings: Settings) -> Problem | None:
    """Why no model can be asked at all. None: AI is on."""
    if settings.ai_invented:
        return None
    key = settings.anthropic_api_key.get_secret_value()
    if not key:
        return "no_key"
    # A header cannot hold other signs, and the error about them would show the key.
    return None if key.isascii() and key.replace("-", "").replace("_", "").isalnum() else "bad_key"


def _model_of(settings: Settings, recorder: httpx2.BaseTransport | None = None) -> Model:
    if problem := off_because(settings):
        raise AiError(problem)
    if settings.ai_invented:
        return InventedModel()
    key, url = settings.anthropic_api_key, settings.anthropic_url
    return Claude(key, url, settings.ai_timeout_seconds, recorder)


class Asker:
    def __init__(self, model: Model, ledger: Ledger, margin: Decimal) -> None:
        self._model = model
        self._ledger = ledger
        self.source = model.source  # who answers, for people
        self._margin = margin  # the count of a question is an estimate

    def ask[S: BaseModel](self, run: Run, question: Question[S]) -> S:
        prices = MODELS.get(question.model)
        if prices is None:
            raise AiError("unknown_model")

        # Even the free count is not asked for when the answer alone could pass a limit.
        least = prices.cost(0, question.max_tokens)
        number = self._ledger.begin(
            *(run, question.agent, self._model.source, question.model, question.max_tokens, least)
        )
        try:
            counted = self._model.count(question)
        except ModelError as error:
            self._ended(number, question, "failed", Decimal(0), error.problem, str(error))
            raise AiError(error.problem) from None
        most_input = int(counted * (1 + self._margin)) + 1
        self._ledger.raise_to(number, prices.highest(most_input, question.max_tokens))

        # From here on it may cost money. Whatever happens, the highest cost stays until the
        # real one is known, also when the app stops in the middle.
        try:
            reply = self._model.send(question)
        except ModelError as error:
            state: State = "unknown" if error.paid else "failed"
            cost = None if error.paid else Decimal(0)
            self._ended(number, question, state, cost, error.problem, str(error))
            raise AiError(error.problem) from None

        value, problem = None, reply.problem
        if problem is None:
            try:
                value = question.shape.model_validate_json(reply.text)
            except ValidationError:
                problem = "wrong_shape"
        tokens = (reply.input_tokens, reply.output_tokens)
        state = "answered" if value is not None else "failed"
        self._ended(number, question, state, prices.cost(*tokens), problem, "", tokens)
        if value is None:
            raise AiError(problem or "odd")
        return value

    def _ended(
        self,
        number: int,
        question: Question[Any],
        state: State,
        cost: Decimal | None,
        problem: Problem | None,
        detail: str,
        tokens: tuple[int, int] | None = None,
    ) -> None:
        self._ledger.end(number, state, cost, tokens, problem)
        fields = {
            "call": number,
            "agent": question.agent,
            "model": question.model,
            "state": state,
            "cost": None if cost is None else str(cost),
            "problem": problem,
            "why": detail,
        }
        log.log(
            logging.WARNING if problem else logging.INFO, "model call", extra={"fields": fields}
        )


def asker(
    engine: Engine, settings: Settings, recorder: httpx2.BaseTransport | None = None
) -> Asker:
    """The way in for all other code. It never hands out a model that skips the limit."""
    model = _model_of(settings, recorder)
    return Asker(model, Ledger(engine, limits_of(settings)), settings.ai_count_margin)
