"""The limit and the ledger, with a real PostgreSQL."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from threading import Barrier
from time import monotonic, sleep
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from floor import ai_check
from floor.app import create_app
from floor.core.database import get_session
from floor.core.settings import Settings, get_settings
from floor.llm.ask import Asker
from floor.llm.ask import asker as real_asker
from floor.llm.ledger import LOCK, Ledger, Limits, Run
from floor.llm.models import AiCall
from floor.llm.problems import AiError
from floor.llm.recordings import Replay
from floor.llm.routes import get_now
from floor.prepare import migrate
from tests.llm_answers import (
    HAIKU,
    PLANTED,
    SONNET,
    Network,
    Word,
    claude,
    failure,
    message,
    question,
)

pytestmark = pytest.mark.database

NOW = datetime(2026, 12, 31, 23, 59, tzinfo=UTC)
# 100 tokens in, and the 2% and the one that are set aside for a wrong count, then 1000 out.
HIGHEST = Decimal("0.0005103")
REAL = Decimal("0.000035")  # 100 in and 50 out
FREE = Decimal(0)


@pytest.fixture
def ledger_engine(engine: Engine) -> Engine:
    migrate(engine)
    return engine


def asker(
    engine: Engine,
    network: Network,
    month: str = "3",
    one_run: str = "0.50",
    now: datetime = NOW,
) -> Asker:
    limits = Limits({"run": Decimal("7"), "test": Decimal(month)}, Decimal(one_run))
    return Asker(claude(network), Ledger(engine, limits, lambda: now), Decimal("0.02"))


def rows(engine: Engine) -> list[AiCall]:
    with Session(engine, expire_on_commit=False) as session:
        return list(session.scalars(select(AiCall).order_by(AiCall.id)))


def test_the_highest_cost_is_set_aside_before_and_the_real_one_after(
    ledger_engine: Engine,
) -> None:
    before: list[AiCall] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        before.extend(rows(ledger_engine))  # what another process sees during the call
        return message()

    run = Run("test")
    value = asker(ledger_engine, Network(answer)).ask(run, question())
    assert value == Word(word="ready")
    [during] = before
    assert (during.state, during.cost, during.input_tokens) == ("open", HIGHEST, None)
    [after] = rows(ledger_engine)
    assert (after.state, after.cost, after.problem) == ("answered", REAL, None)
    assert (after.input_tokens, after.output_tokens, after.max_tokens) == (100, 50, 1000)
    assert (after.run_id, after.purpose, after.agent) == (run.id, "test", "tester")
    assert (after.source, after.model, after.asked_at) == ("Anthropic", HAIKU, NOW)


def test_a_long_prompt_costs_haikus_higher_price(ledger_engine: Engine) -> None:
    network = Network(message(input_tokens=120_000, output_tokens=1000), counted=120_000)
    asker(ledger_engine, network).ask(Run("test"), question())
    assert rows(ledger_engine)[0].cost == Decimal("0.0625")  # 0.06 + 0.0025


@pytest.mark.parametrize(
    ("month", "one_run", "problem"),
    [("0", "0.50", "month_limit"), ("3", "0", "run_limit"), ("0.0004", "0.50", "month_limit")],
)
def test_without_room_for_the_answer_nothing_leaves_the_computer(
    ledger_engine: Engine, month: str, one_run: str, problem: str
) -> None:
    network = Network(message())
    with pytest.raises(AiError) as caught:
        asker(ledger_engine, network, month, one_run).ask(Run("test"), question())
    assert caught.value.problem == problem
    assert network.asked == []
    [row] = rows(ledger_engine)
    assert (row.state, row.cost, row.problem) == ("stopped", FREE, problem)


def test_without_room_for_the_question_only_the_free_count_was_made(
    ledger_engine: Engine,
) -> None:
    network = Network(message(), counted=100)
    with pytest.raises(AiError):
        asker(ledger_engine, network, month="0.00051").ask(Run("test"), question())
    assert (len(network.asked), len(network.paid)) == (1, 0)
    assert rows(ledger_engine)[0].state == "stopped"
    # Exactly enough is enough, and the stopped one took nothing.
    asker(ledger_engine, network, month=str(HIGHEST)).ask(Run("test"), question())
    assert len(network.paid) == 1


def test_what_was_spent_counts_and_each_purpose_has_its_own_month(ledger_engine: Engine) -> None:
    network = Network(message())
    room_for_one = str(HIGHEST + REAL - Decimal("0.0000001"))
    asker(ledger_engine, network, room_for_one).ask(Run("test"), question())
    with pytest.raises(AiError) as caught:
        asker(ledger_engine, network, room_for_one).ask(Run("test"), question())
    assert caught.value.problem == "month_limit"
    asker(ledger_engine, network, room_for_one).ask(Run("run"), question())
    # Two minutes later it is January.
    january = NOW + timedelta(minutes=2)
    asker(ledger_engine, network, room_for_one, now=january).ask(Run("test"), question())
    assert len(network.paid) == 3


def test_the_calls_of_one_run_share_its_limit(ledger_engine: Engine) -> None:
    network = Network(message())
    one_run = str(HIGHEST + REAL - Decimal("0.0000001"))
    run = Run("test")
    asker(ledger_engine, network, one_run=one_run).ask(run, question())
    with pytest.raises(AiError) as caught:
        asker(ledger_engine, network, one_run=one_run).ask(run, question())
    assert caught.value.problem == "run_limit"
    asker(ledger_engine, network, one_run=one_run).ask(Run("test"), question())
    assert len(network.paid) == 2


def test_calls_at_once_cannot_pass_the_limit_together(ledger_engine: Engine) -> None:
    together = Barrier(8)

    class Meeting(Network):
        """All eight have their count before the first one goes on to reserve its call."""

        def handle_request(self, request: httpx2.Request) -> httpx2.Response:
            if request.url.path == "/v1/messages/count_tokens":
                together.wait(20)
            return super().handle_request(request)

    # A long question, so that nearly all of the cost is reserved after the count.
    highest = Decimal("0.0056001")  # 51,001 in and 1000 out

    def one(network: Network, now: datetime) -> str:
        try:
            asker(ledger_engine, network, str(highest * 3), now=now).ask(Run("test"), question())
        except AiError as error:
            return error.problem
        return "answered"

    # Without the lock a round can still end well by luck, so there are several, a month each.
    for month in range(1, 7):
        now = datetime(2027, month, 1, tzinfo=UTC)
        network = Meeting(httpx2.ReadTimeout("silence"), counted=50_000)  # the highest cost stays
        with ThreadPoolExecutor(8) as pool:
            ended = sorted(pool.map(lambda _, n=network, at=now: one(n, at), range(8)))
        assert ended == ["month_limit"] * 5 + ["no_answer"] * 3
        assert len(network.paid) == 3


def test_a_call_that_crosses_the_months_end_counts_in_the_new_month(ledger_engine: Engine) -> None:
    clock = iter([NOW] + [NOW + timedelta(minutes=2)] * 2)  # begun, counted, ended
    limits = Limits({"run": Decimal(7), "test": HIGHEST}, Decimal("0.50"))
    network = Network(httpx2.ReadTimeout("silence"))
    crossing = Asker(
        claude(network), Ledger(ledger_engine, limits, clock.__next__), Decimal("0.02")
    )
    with pytest.raises(AiError):
        crossing.ask(Run("test"), question())
    assert rows(ledger_engine)[0].asked_at == NOW + timedelta(minutes=2)
    # So January is full now.
    january = NOW + timedelta(minutes=3)
    with pytest.raises(AiError) as caught:
        asker(ledger_engine, network, str(HIGHEST), now=january).ask(Run("test"), question())
    assert caught.value.problem == "month_limit"


@pytest.mark.parametrize(
    ("answer", "state", "cost", "problem"),
    [
        (httpx2.ReadTimeout("silence"), "unknown", HIGHEST, "no_answer"),
        (failure(500, "api_error", "fault"), "unknown", HIGHEST, "server_error"),
        (failure(429, "rate_limit_error", "slow"), "failed", FREE, "too_many"),
        (failure(401, "authentication_error", "no"), "failed", FREE, "key_refused"),
        (httpx2.ConnectError("no route"), "failed", FREE, "unreachable"),
        (message(stop="refusal", text=None), "failed", REAL, "refusal"),
        (message(stop="max_tokens"), "failed", REAL, "cut_off"),
        (message(stop="schema_enforcement_failed"), "failed", REAL, "wrong_shape"),
        (message(text='{"word": "other"}'), "failed", REAL, "wrong_shape"),
        (message(text="not json"), "failed", REAL, "wrong_shape"),
    ],
)
def test_what_a_failed_call_counts_as(
    ledger_engine: Engine,
    answer: httpx2.Response | Exception,
    state: str,
    cost: Decimal,
    problem: str,
) -> None:
    with pytest.raises(AiError) as caught:
        asker(ledger_engine, Network(answer)).ask(Run("test"), question())
    assert caught.value.problem == problem
    [row] = rows(ledger_engine)
    assert (row.state, row.cost, row.problem) == (state, cost, problem)


def test_a_failed_count_costs_nothing_and_no_call_is_made(ledger_engine: Engine) -> None:
    class NoCount(Network):
        def handle_request(self, request: httpx2.Request) -> httpx2.Response:
            self.asked.append(request)
            return failure(500, "api_error", "fault")

    network = NoCount(message())
    with pytest.raises(AiError):
        asker(ledger_engine, network).ask(Run("test"), question())
    assert network.paid == []
    [row] = rows(ledger_engine)
    assert (row.state, row.cost, row.problem) == ("failed", FREE, "server_error")


class Stopped(BaseException):
    """Like the app being switched off: nothing after it runs."""


def test_a_call_cut_off_by_a_stop_stays_at_its_highest_cost(ledger_engine: Engine) -> None:
    def stop(request: httpx2.Request) -> httpx2.Response:
        raise Stopped

    with pytest.raises(Stopped):
        asker(ledger_engine, Network(stop)).ask(Run("test"), question())
    [row] = rows(ledger_engine)
    assert (row.state, row.cost) == ("open", HIGHEST)
    with pytest.raises(AiError):
        asker(ledger_engine, Network(message()), month=str(HIGHEST)).ask(Run("test"), question())


def test_a_wait_for_the_lock_over_the_months_end_counts_in_the_new_month(
    ledger_engine: Engine,
) -> None:
    clock = [NOW]
    limits = Limits({"run": Decimal(7), "test": Decimal(3)}, Decimal("0.50"))
    ledger = Ledger(ledger_engine, limits, lambda: clock[0])
    january = NOW + timedelta(minutes=2)
    number = 0

    def begin() -> int:
        return ledger.begin(Run("test"), "tester", "Anthropic", HAIKU, 1000, HIGHEST)

    def raise_to() -> int:
        ledger.raise_to(number, HIGHEST)
        return number

    for step in ("begin", "raise_to"):
        clock[0] = NOW
        with ThreadPoolExecutor(1) as pool, ledger_engine.connect() as other:
            other.execute(text("SELECT pg_advisory_xact_lock(:lock)"), {"lock": LOCK})
            waiting = pool.submit(begin if step == "begin" else raise_to)
            until = monotonic() + 10
            while not other.scalar(text("SELECT count(*) FROM pg_locks WHERE NOT granted")):
                assert monotonic() < until and not waiting.done()
                sleep(0.01)
            clock[0] = january
            other.rollback()
            number = waiting.result(10)
        assert rows(ledger_engine)[0].asked_at == january


def test_an_unknown_model_is_refused(ledger_engine: Engine) -> None:
    network = Network(message())
    with pytest.raises(AiError) as caught:
        asker(ledger_engine, network).ask(Run("test"), question(model="claude-opus-5-6"))
    assert caught.value.problem == "unknown_model"
    assert network.asked == [] and rows(ledger_engine) == []


# --- The screen, and `make ai-check`


@pytest.fixture
def settings() -> Settings:
    return Settings(anthropic_api_key=SecretStr(PLANTED))


@pytest.fixture
def client(ledger_engine: Engine, settings: Settings) -> Iterator[TestClient]:
    app = create_app()

    def one_session() -> Iterator[Session]:
        with Session(ledger_engine) as one:
            yield one

    app.dependency_overrides[get_session] = one_session
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_now] = lambda: NOW
    with TestClient(app, base_url="http://localhost") as one:
        yield one


def checked(
    engine: Engine, settings: Settings, network: httpx2.BaseTransport
) -> tuple[bool, list[str]]:
    return ai_check.check(engine, settings, real_asker(engine, settings, network))


def activity(client: TestClient) -> Any:
    answer = client.get("/activity")
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_the_screen_gets_the_calls_and_the_month(client: TestClient, ledger_engine: Engine) -> None:
    empty = activity(client)
    assert (empty["off"], empty["runs"], empty["runs_in_all"]) == (None, [], 0)
    assert empty["month"] == "2026-12-01T00:00:00Z"

    asker(ledger_engine, Network(message())).ask(Run("test"), question(model=SONNET))
    with pytest.raises(AiError):
        asker(ledger_engine, Network(message()), month="0").ask(Run("test"), question())
    shown = activity(client)
    assert [(one["purpose"], Decimal(one["spent"])) for one in shown["budgets"]] == [
        ("run", 0),
        ("test", Decimal("0.0007")),  # 100 in at 2 dollars and 50 out at 10
    ]
    [stopped], [answered] = [one["calls"] for one in shown["runs"]]
    assert (stopped["state"], stopped["highest"]) == ("stopped", False)
    assert stopped["why"].startswith("This month's limit leaves no room")
    assert (answered["state"], answered["why"], answered["model"]) == ("answered", None, SONNET)


def test_the_calls_of_a_run_stand_together(client: TestClient, ledger_engine: Engine) -> None:
    runs = [Run("run"), Run("test")]
    for run in (*runs, *runs, runs[0]):
        asker(ledger_engine, Network(message())).ask(run, question())
    shown = activity(client)
    assert shown["runs_in_all"] == 2
    first, second = shown["runs"]
    assert (first["run_id"], len(first["calls"]), first["highest"]) == (runs[0].id, 3, False)
    assert (second["run_id"], len(second["calls"])) == (runs[1].id, 2)
    assert Decimal(first["cost"]) == sum(Decimal(one["cost"]) for one in first["calls"]) > 0


@pytest.mark.parametrize(("minutes", "state"), [(1, "open"), (16, "unknown")])
def test_a_call_left_open_is_shown_as_unknown_after_a_while(
    client: TestClient, ledger_engine: Engine, minutes: int, state: str
) -> None:
    asked = NOW - timedelta(minutes=minutes)
    ledger = Ledger(ledger_engine, Limits({"run": Decimal(7)}, Decimal(1)), lambda: asked)
    ledger.begin(Run("run"), "tester", "Anthropic", HAIKU, 1000, HIGHEST)
    [run] = activity(client)["runs"]
    [call] = run["calls"]
    assert (run["highest"], Decimal(run["cost"])) == (True, HIGHEST)
    assert (call["state"], call["highest"], Decimal(call["cost"])) == (state, True, HIGHEST)


@pytest.mark.parametrize("settings", [Settings(anthropic_api_key=SecretStr(""))])
def test_without_a_key_the_app_works_and_says_that_ai_is_off(client: TestClient) -> None:
    assert client.get("/health").status_code == 200
    assert client.get("/companies").status_code == 200
    assert activity(client)["off"] == "AI is off, because there is no key."


def test_the_check_says_what_it_cost_and_then_that_the_limit_stops_it(
    ledger_engine: Engine, settings: Settings
) -> None:
    network = Network(message(input_tokens=200, output_tokens=40))
    good, said = checked(ledger_engine, settings, network)
    assert good
    assert said[:3] == [
        "The call worked: Anthropic answered.",
        "This call: 0.000040 USD (200 tokens in, 40 out).",
        "Testing this month: 0.000040 of 3 USD.",
    ]
    nothing = settings.model_copy(update={"ai_test_month_usd": Decimal(0)})
    good, said = checked(ledger_engine, nothing, network)
    assert not good
    assert said[0].startswith("No answer. This month's limit leaves no room")
    assert len(network.paid) == 1


def test_the_check_without_a_key_says_how_to_turn_ai_on(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(ai_check, "get_settings", Settings)
    assert ai_check.main([]) == 1
    out, err = capsys.readouterr()
    assert out == "" and "there is no key" in err and "FLOOR_ANTHROPIC_API_KEY=<your key>" in err


def test_the_check_prints_a_recording_that_can_be_replayed(
    ledger_engine: Engine,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    network = Network(message())
    monkeypatch.setattr(ai_check, "get_settings", lambda: settings)
    monkeypatch.setattr(ai_check, "get_engine", lambda: ledger_engine)
    monkeypatch.setattr(httpx2, "HTTPTransport", lambda: network)
    assert ai_check.main(["--record"]) == 0
    out, err = capsys.readouterr()
    assert "The call worked" in err and PLANTED not in out + err
    good, _ = checked(ledger_engine, settings, Replay(json.loads(out)))
    assert good and len(network.paid) == 1

    # A call that failed leaves nothing to keep.
    network.answer = failure(500, "api_error", "fault")
    assert ai_check.main(["--record"]) == 1
    assert capsys.readouterr().out == ""


def test_the_check_with_the_invented_model(ledger_engine: Engine) -> None:
    settings = Settings(ai_invented=True)
    good, said = ai_check.check(ledger_engine, settings, real_asker(ledger_engine, settings))
    assert good and "an invented model" in said[0]


def test_the_key_gets_into_no_row_log_or_answer(
    client: TestClient,
    ledger_engine: Engine,
    settings: Settings,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    said: list[str] = []
    echo = f"invalid key {PLANTED}"
    for answer in (
        message(),
        failure(401, "authentication_error", echo),
        failure(400, "invalid_request_error", echo),
        failure(500, "api_error", echo),
        httpx2.ReadTimeout(echo),
        message(text=PLANTED),
    ):
        network = Network(answer)
        said += checked(ledger_engine, settings, network)[1]
        # The key was really there.
        assert PLANTED in network.asked[0].headers["authorization"]
    with ledger_engine.connect() as connection:
        stored = [str(row) for row in connection.execute(text("SELECT * FROM ai_calls"))]
    assert len(stored) == 6
    ours = [str(vars(one)) for one in caplog.records if one.name.startswith("floor")]
    assert len(ours) >= 6
    for place in (stored, said, ours, [client.get("/activity").text]):
        assert PLANTED not in "\n".join(place)
