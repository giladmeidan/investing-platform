"""The price table, the real model's reader, and recordings. No database and no network."""

from __future__ import annotations

import json
import logging
import socket
from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx2
import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy import create_engine

from floor.ai_check import QUESTION
from floor.core.logs import set_up_logs
from floor.core.settings import Settings
from floor.llm.ask import asker, off_because
from floor.llm.claude import Claude
from floor.llm.model import ModelError
from floor.llm.prices import MODELS
from floor.llm.problems import AiError, Problem
from floor.llm.recordings import MissingRecording, Recorder, Replay
from tests.llm_answers import HAIKU, PLANTED, SONNET, Network, claude, failure, message, question
from tests.ways_to_a_model import ways_around


@pytest.mark.parametrize(
    ("model", "tokens", "cost"),
    [
        (HAIKU, (100_000, 10_000), "0.015"),  # 0.01 + 0.005
        (HAIKU, (100_001, 10_000), "0.0750005"),  # one token more: all of it at the higher price
        (SONNET, (30_000, 8_000), "0.14"),  # 0.06 + 0.08
        (SONNET, (200_000, 0), "0.4"),  # Sonnet has one price for every length
        (HAIKU, (0, 0), "0"),
    ],
)
def test_the_cost_of_a_call(model: str, tokens: tuple[int, int], cost: str) -> None:
    assert MODELS[model].cost(*tokens) == Decimal(cost)


@pytest.mark.parametrize(
    ("model", "counted", "cost"),
    [
        (HAIKU, 90_000, "0.0095"),
        (HAIKU, 90_001, "0.0475005"),  # the count may be too low, so the higher price already
        (SONNET, 99_000, "0.208"),
    ],
)
def test_the_highest_cost_near_a_higher_price(model: str, counted: int, cost: str) -> None:
    assert MODELS[model].highest(counted, 1000) == Decimal(cost)


def test_nothing_goes_around_the_limit() -> None:
    root = Path(__file__).parents[1]
    files = sorted((root / "floor").rglob("*.py"))
    assert len(files) > 40
    for path in files:
        module = ".".join(path.relative_to(root).with_suffix("").parts)
        assert ways_around(path.read_text(), module) == [], module


@pytest.mark.parametrize(
    "source",
    [
        "import anthropic",
        "import anthropic.types as x",
        "from anthropic import Anthropic",
        "from langchain_anthropic import ChatAnthropic",
        "from langchain.chat_models import init_chat_model",
        "import floor.llm.claude",
        "import floor.llm.ask as ask",
        "from floor.llm.claude import Claude",
        "from floor.llm import claude",
        "from floor.llm import ask",
        "from floor.llm import *",
        "from floor.llm.ask import *",
        "from floor.llm.ask import _model_of",
        "from floor.llm.ask import Claude",
        "from floor import llm",
        "import floor",
        "from ..llm import claude",
        "from ..llm.claude import Claude",
        "from .. import llm",
        "def later():\n    from floor.llm.claude import Claude",
        "from importlib import import_module\nimport_module('floor.llm.claude')",
        "import importlib\nimportlib.import_module('anthropic')",
        "__import__('anthropic')",
        "asker(engine, settings)._model.send(question)",
        "settings.anthropic_api_key.get_secret_value()",
    ],
)
def test_each_way_around_the_limit_is_found(source: str) -> None:
    assert ways_around(source, "floor.companies.around")


def test_the_way_through_the_limit_is_open() -> None:
    good = "from floor.llm.ask import asker\nfrom ..llm.ledger import Run\nimport langchain_core"
    assert ways_around(good, "floor.companies.good") == []
    # Inside `floor/llm` too, only one file has the real model.
    assert ways_around("from floor.llm.claude import Claude", "floor.llm.page")
    assert ways_around("from .claude import Claude", "floor.llm.page")
    assert ways_around("import anthropic", "floor.llm.ask")


def test_the_real_model_is_asked_once_and_as_we_meant() -> None:
    network = Network(message(input_tokens=11, output_tokens=7))
    model = claude(network)
    assert model.count(question()) == 100
    reply = model.send(question())
    assert (reply.input_tokens, reply.output_tokens, reply.problem) == (11, 7, None)
    assert json.loads(reply.text) == {"word": "ready"}
    [asked] = network.paid
    assert (asked["model"], asked["max_tokens"]) == (HAIKU, 1000)
    assert asked["inference_geo"] == "global"
    assert asked["output_config"]["effort"] == "medium"
    assert asked["output_config"]["format"]["schema"]["required"] == ["word"]
    assert "tools" not in asked and "cache_control" not in json.dumps(asked)


def test_the_real_line_is_kept_open_and_follows_no_redirect() -> None:
    client: Any = Claude(SecretStr(PLANTED), "https://api.anthropic.com", 5)._client._client
    assert not client.follow_redirects
    options = client._transport._pool._socket_options or []
    assert (socket.SOL_SOCKET, socket.SO_KEEPALIVE, True) in options


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        (message(stop="refusal", text=None), "refusal"),
        (message(stop="max_tokens", text='{"wor'), "cut_off"),
        (message(stop="model_context_window_exceeded"), "cut_off"),
        (message(stop="schema_enforcement_failed", text=None), "wrong_shape"),
        (message(stop="end_turn", text=None), "wrong_shape"),
        (message(stop="pause_turn"), "odd"),
        (message(stop="something new"), "odd"),
    ],
)
def test_an_answer_of_no_use_keeps_its_tokens(answer: httpx2.Response, problem: Problem) -> None:
    reply = claude(Network(answer)).send(question())
    assert reply.problem == problem
    assert (reply.input_tokens, reply.output_tokens) == (100, 50)


WORKSPACE = "You have reached your specified workspace API usage limits. You will regain access on"
LOW = "Your credit balance is too low to access the Anthropic API."


@pytest.mark.parametrize(
    ("answer", "problem", "paid"),
    [
        (failure(401, "authentication_error", "invalid x-api-key"), "key_refused", False),
        (failure(403, "permission_error", "no"), "key_refused", False),
        (failure(402, "billing_error", "no"), "no_credit", False),
        (failure(400, "invalid_request_error", LOW), "no_credit", False),
        (failure(400, "invalid_request_error", WORKSPACE), "console_limit", False),
        (
            failure(429, "rate_limit_error", "tier", "enforced_spend_limit_reached"),
            *("console_limit", False),
        ),
        (failure(429, "rate_limit_error", "slow down"), "too_many", False),
        (failure(400, "invalid_request_error", "max_tokens: too large"), "bad_request", False),
        (failure(404, "not_found_error", "model"), "bad_request", False),
        (failure(500, "api_error", "fault"), "server_error", True),
        (failure(504, "timeout_error", "late"), "no_answer", True),
        (failure(408, "timeout_error", "late"), "no_answer", True),
        (failure(499, "api_error", "closed"), "no_answer", True),
        (failure(413, "request_too_large", "long"), "bad_request", False),
        (failure(409, "conflict_error", "new"), "odd", True),
        (failure(529, "overloaded_error", "busy"), "server_error", True),
        (httpx2.ConnectError("no route"), "unreachable", False),
        (httpx2.ConnectTimeout("no route"), "unreachable", False),
        (httpx2.ReadTimeout("silence"), "no_answer", True),
        (httpx2.RemoteProtocolError("cut"), "no_answer", True),
        (httpx2.Response(307, headers={"location": "/v1/messages"}), "odd", True),
        (httpx2.Response(200, content=b"<html>"), "odd", True),
        (message(cache_read_input_tokens=5), "odd", True),
        (httpx2.Response(200, json={"type": "message"}), "odd", True),
        (message(output_tokens=-1), "odd", True),
        (message(input_tokens="many"), "odd", True),
    ],
)
def test_every_failure_has_its_problem_and_is_tried_once(
    answer: httpx2.Response | Exception, problem: Problem, paid: bool
) -> None:
    network = Network(answer)
    with pytest.raises(ModelError) as caught:
        claude(network).send(question())
    assert (caught.value.problem, caught.value.paid) == (problem, paid)
    assert len(network.paid) == 1
    # Nothing that Anthropic wrote, and no chain that leads to the request with its key.
    assert "invalid" not in str(caught.value) and WORKSPACE not in str(caught.value)
    assert caught.value.__cause__ is None and caught.value.__suppress_context__


@pytest.mark.parametrize(
    ("key", "problem"),
    [
        ("", "no_key"),
        (PLANTED, None),
        ("sk ant", "bad_key"),
        ("sk-ant\n", "bad_key"),
        ("“sk-ant”", "bad_key"),
    ],
)
def test_ai_is_off_without_a_usable_key(key: str, problem: Problem | None) -> None:
    settings = Settings(anthropic_api_key=SecretStr(key))
    assert off_because(settings) == problem
    if problem:
        with pytest.raises(AiError) as caught:
            asker(create_engine("postgresql+psycopg://"), settings)
        assert key == "" or key not in str(caught.value)


def test_the_limits_are_the_owners() -> None:
    settings = Settings()
    assert settings.ai_month_usd == 7
    assert settings.ai_test_month_usd == 3
    assert settings.ai_one_run_usd == Decimal("0.50")
    for wrong in ("-1", "NaN", "Infinity", "seven"):
        with pytest.raises(ValidationError):
            Settings.model_validate({"ai_month_usd": wrong})


@pytest.fixture
def same_logs_after() -> Iterator[None]:
    root = logging.getLogger()
    before = root.handlers[:], root.level
    yield
    root.handlers[:], root.level = before
    for name in ("anthropic", "httpx2", "httpcore2"):
        logging.getLogger(name).setLevel(logging.NOTSET)


def test_the_loudest_logs_hold_neither_key_nor_question(
    same_logs_after: None, capsys: pytest.CaptureFixture[str]
) -> None:
    set_up_logs("DEBUG")
    model = claude(Network(failure(401, "authentication_error", f"bad key {PLANTED}")))
    model.count(question())
    with pytest.raises(ModelError) as caught:
        model.send(question())
    logging.getLogger("floor").error("it failed", exc_info=caught.value)
    out, err = capsys.readouterr()
    assert "it failed" in out
    for hidden in (PLANTED, "A secret prompt"):
        assert hidden not in out + err
    assert PLANTED not in repr(Settings(anthropic_api_key=SecretStr(PLANTED)))


def test_a_recording_holds_no_key_and_answers_the_same_question_again() -> None:
    recorder = Recorder(Network(message(output_tokens=9)))
    first = claude(recorder)
    first.count(question())
    first.send(question())
    kept = json.dumps(recorder.kept)
    assert len(recorder.kept) == 2 and PLANTED not in kept

    again = claude(Replay(json.loads(kept)), key="another")
    assert again.count(question()) == 100
    assert again.send(question()).output_tokens == 9
    with pytest.raises(MissingRecording):
        again.send(question(max_tokens=1001))


def test_the_real_answer_kept_from_the_owners_mac() -> None:
    kept = Path(__file__).parent / "recordings/ai-check.json"
    real = claude(Replay(json.loads(kept.read_text())))
    assert real.count(QUESTION) == 230
    reply = real.send(QUESTION)
    assert QUESTION.shape.model_validate_json(reply.text).word == "ready"
    assert (reply.input_tokens, reply.output_tokens, reply.problem) == (230, 11, None)
    assert MODELS[QUESTION.model].cost(230, 11) == Decimal("0.0000285")


def test_a_failure_is_not_recorded() -> None:
    recorder = Recorder(Network(failure(500, "api_error", "fault")))
    with pytest.raises(ModelError):
        claude(recorder).send(question())
    assert recorder.kept == {}
