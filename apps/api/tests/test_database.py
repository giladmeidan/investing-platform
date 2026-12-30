from __future__ import annotations

from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import Engine, inspect, text
from sqlalchemy.orm import Session

from floor.app import create_app
from floor.companies import store
from floor.companies.list_file import ListError
from floor.core.database import Base, get_session
from floor.prepare import migrate, prepare

pytestmark = pytest.mark.database

APPLE = "  - { name: Apple, ticker: AAPL, market: US, sec_id: 320193, reports: domestic }"
COKE = "  - { name: Coca-Cola, ticker: KO, market: US, sec_id: 21344, reports: domestic }"
BEZEQ = "  - { name: Bezeq, ticker: BEZQ.TA, market: IL, reports: none }"


def start_with(engine: Engine, folder: Path, *lines: str) -> str:
    path = folder / "list.yaml"
    path.write_text("\n".join(["companies:", *lines]))
    return prepare(engine, str(path))


def names(engine: Engine) -> list[str]:
    with Session(engine) as session:
        return [company.name for company in store.shown(session)]


def test_the_migrations_make_exactly_the_tables_of_the_code(engine: Engine) -> None:
    migrate(engine)
    migrate(engine)  # a second start changes nothing
    with engine.connect() as connection:
        context = MigrationContext.configure(connection)
        assert compare_metadata(context, Base.metadata) == []


def test_a_changed_list_is_taken_in(engine: Engine, tmp_path: Path) -> None:
    assert start_with(engine, tmp_path, APPLE, COKE).endswith("(2 companies)")
    assert names(engine) == ["Apple", "Coca-Cola"]
    start_with(engine, tmp_path, BEZEQ, APPLE.replace("Apple", "Apple Inc."))
    assert names(engine) == ["Bezeq", "Apple Inc."]


def test_a_company_off_the_list_is_hidden_and_comes_back_as_the_same(
    engine: Engine, tmp_path: Path
) -> None:
    def coke() -> tuple[int, bool]:
        with engine.connect() as connection:
            row = connection.execute(
                text("SELECT id, hidden_at IS NOT NULL FROM companies WHERE ticker = 'KO'")
            ).one()
        return row[0], row[1]

    start_with(engine, tmp_path, APPLE, COKE)
    number, _ = coke()
    start_with(engine, tmp_path, APPLE)
    assert names(engine) == ["Apple"]
    assert coke() == (number, True)
    start_with(engine, tmp_path, APPLE, COKE)
    assert coke() == (number, False)


def test_a_mistake_in_the_list_changes_nothing(engine: Engine, tmp_path: Path) -> None:
    with pytest.raises(ListError):
        start_with(engine, tmp_path, APPLE, APPLE)
    assert inspect(engine).get_table_names() == []
    start_with(engine, tmp_path, APPLE)
    with pytest.raises(ListError):
        start_with(engine, tmp_path, COKE, COKE)
    assert names(engine) == ["Apple"]


def test_the_api_answers_with_the_list(engine: Engine, tmp_path: Path) -> None:
    start_with(engine, tmp_path, APPLE, BEZEQ)
    app = create_app()

    def session():  # type: ignore[no-untyped-def]
        with Session(engine) as one:
            yield one

    app.dependency_overrides[get_session] = session
    with TestClient(app, base_url="http://localhost") as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert client.get("/companies").json() == [
            {
                "ticker": "AAPL",
                "name": "Apple",
                "market": "US",
                "reports": "domestic",
                "price": None,
            },
            {
                "ticker": "BEZQ.TA",
                "name": "Bezeq",
                "market": "IL",
                "reports": "none",
                "price": None,
            },
        ]
