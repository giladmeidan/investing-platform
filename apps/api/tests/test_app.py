"""What holds for every request. No database: port 1 answers nothing."""

import json
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from floor.app import create_app
from floor.core.database import get_session, make_engine


@pytest.fixture
def client() -> Iterator[TestClient]:
    engine = make_engine("postgresql+psycopg://floor:floor@127.0.0.1:1/floor", connect_seconds=1)

    def session() -> Iterator[Session]:
        with Session(engine) as one:
            yield one

    app = create_app()
    app.dependency_overrides[get_session] = session

    @app.get("/broken")
    def broken() -> None:
        raise RuntimeError("a detail for the log only")

    @app.get("/number")
    def number(value: int) -> int:
        return value

    with TestClient(app, base_url="http://localhost:8100") as one:
        yield one
    engine.dispose()


@pytest.mark.parametrize(
    ("path", "status", "code"),
    [
        ("/health", 503, "database_unavailable"),
        ("/companies", 503, "database_unavailable"),
        ("/nothing", 404, "not_found"),
        ("/number?value=x", 422, "invalid_request"),
        ("/broken", 500, "unexpected"),
    ],
)
def test_every_error_has_the_same_shape(
    client: TestClient, path: str, status: int, code: str
) -> None:
    answer = client.get(path)
    assert answer.status_code == status
    assert set(answer.json()) == {"error"}
    error = answer.json()["error"]
    assert error["code"] == code
    assert error["request_id"] == answer.headers["X-Request-ID"]
    assert "a detail for the log only" not in answer.text


@pytest.mark.parametrize(
    "host", ["evil.example", "evil.example:8100", "localhost.evil.example", ""]
)
def test_a_foreign_host_name_is_refused(client: TestClient, host: str) -> None:
    answer = client.get("/number?value=1", headers={"Host": host})
    assert answer.status_code == 400
    assert answer.json()["error"]["code"] == "foreign_host"


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1:8100", "LOCALHOST:8100"])
def test_this_computers_names_are_let_in(client: TestClient, host: str) -> None:
    assert client.get("/number?value=1", headers={"Host": host}).json() == 1


def test_the_log_has_the_request_number(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    create_app()  # sends the logs to the captured output
    number = client.get("/broken").headers["X-Request-ID"]
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    mine = [line for line in lines if line["request_id"] == number]
    assert "a detail for the log only" in mine[0]["error"]
    assert (mine[1]["path"], mine[1]["status"]) == ("/broken", 500)


def test_a_web_page_cannot_change_anything(client: TestClient) -> None:
    answer = client.post("/companies/AAPL/refresh", headers={"Origin": "http://evil.example"})
    assert (answer.status_code, answer.json()["error"]["code"]) == (403, "foreign_page")
