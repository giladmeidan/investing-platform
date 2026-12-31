"""A question from the button to its answer, with a real PostgreSQL and a model that we play."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, cast

import httpx2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from floor.agents import runs
from floor.agents.ask import work
from floor.agents.ask.models import AskQuestion, AskSource
from floor.agents.ask.prompts import ANSWER, UNDERSTAND
from floor.agents.ask.routes import get_question_asker
from floor.agents.ask.search import Shelf
from floor.agents.prompts import CHECK
from floor.agents.routes import get_start
from floor.agents.saved import connect, make_tables
from floor.app import create_app
from floor.companies.models import (
    Announcement,
    AnnouncementDocument,
    AnnouncementPassage,
    Company,
    ReportPart,
    ReportPassage,
)
from floor.companies.routes import get_company_reports
from floor.companies.store import take_in
from floor.core import locks
from floor.core.database import get_engine, get_session
from floor.core.settings import Settings, get_settings
from floor.llm.ask import Asker
from floor.llm.ledger import Ledger, Limits
from floor.llm.models import AiCall
from floor.prepare import migrate
from tests.llm_answers import Network, claude, message
from tests.test_company_file_database import (
    APPLE,
    BEZEQ,
    OBEY,
    YEAR,
    Reports,
    Stopped,
    until_it_stops,
    verdict,
)

pytestmark = pytest.mark.database
NUMBER = "0000000001-26-000777"


class Player:
    """Plays all three models. A sentence is supported unless `verdicts` says something else."""

    def __init__(self) -> None:
        self.understood: dict[str, Any] = {}
        self.answered: dict[str, Any] = {}
        self.verdicts: dict[str, dict[str, Any]] = {}
        self.stop_at: int | None = None  # the app stops in the middle of this call
        self.wrong_at: int | None = None  # this answer has no usable form
        self.network = Network(self.answer)

    def looks_for(self, *searches: str, **more: Any) -> None:
        empty = {"companies": ["AAPL"], "outside": [], "beyond": [], "searches": searches}
        flags = {"figures": False, "latest": False, "advice": False}
        self.understood = {**empty, **flags, **more}

    def says(self, *sentences: tuple[str, str], extent: str = "all", **more: Any) -> None:
        """Each with words of the passage that it rests on, or with none."""
        self.answered = {"extent": extent, "not_found": [], "sentences": sentences, **more}

    def answer(self, request: httpx2.Request) -> httpx2.Response:
        at = len(self.network.paid)
        if at == self.stop_at:
            raise Stopped
        if at == self.wrong_at:
            return message(text="No.")
        body = json.loads(request.content)
        prompt = body["messages"][0]["content"]
        who = who_asks(body)
        if who == "reader":
            return message(text=json.dumps(self.understood))
        if who == "checker":
            [sentence] = re.findall(r"<sentence>\n(.*)\n</sentence>", prompt)
            passage = prompt.split("\n<passage ")[1].split("\n")[1]
            good = verdict("supported", " ".join(passage.split()[:3]))
            return message(text=json.dumps(self.verdicts.get(sentence, good)))
        sentences = []
        for words, text, *side in self.answered["sentences"]:
            names = [name for name, held in passages_in(prompt) if words and words in held]
            sentences.append(
                {
                    "company": "AAPL",
                    "side": side[0] if side else "none",
                    "text": text,
                    "passages": names[:1],
                }
            )
        return message(text=json.dumps({**self.answered, "sentences": sentences}))

    def asked(self, who: str) -> list[str]:
        return [
            body["messages"][0]["content"] for body in self.network.paid if who_asks(body) == who
        ]


def who_asks(body: dict[str, Any]) -> str:
    system = body["system"]
    text = system if isinstance(system, str) else system[0]["text"]
    return {UNDERSTAND: "reader", ANSWER: "writer", CHECK: "checker"}[text]


def passages_in(prompt: str) -> list[tuple[str, str]]:
    return re.findall(r'<passage id="(\w+)"[^>]*>\n(.*?)\n</passage>', prompt, re.DOTALL)


@pytest.fixture
def player() -> Player:
    return Player()


@pytest.fixture
def limits() -> Limits:
    return Limits({"run": Decimal(7), "test": Decimal(3)}, Decimal("0.15"))


@pytest.fixture
def client(engine: Engine, player: Player, limits: Limits) -> Iterator[TestClient]:
    migrate(engine)
    make_tables(engine)
    with Session(engine) as session, session.begin():
        take_in(session, [APPLE, BEZEQ])
    app = create_app()

    def one_session() -> Iterator[Session]:
        with Session(engine) as one:
            yield one

    def here() -> runs.Start:
        return until_it_stops

    reports = Reports()
    settings = Settings(anthropic_api_key=SecretStr("key"))
    app.dependency_overrides[get_session] = one_session
    app.dependency_overrides[get_engine] = lambda: engine
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_company_reports] = lambda: reports
    app.dependency_overrides[get_question_asker] = lambda: Asker(
        claude(player.network), Ledger(engine, limits), Decimal("0.02")
    )
    app.dependency_overrides[get_start] = here
    with TestClient(app, base_url="http://localhost") as one:
        yield one


def announce(
    engine: Engine,
    number: str,
    days: int,
    items: list[str],
    pages: list[list[str]],
    form: str = "8-K",
) -> date:
    """Stores an announcement of Apple, filed so many days ago. Each page begins with its title."""
    now = datetime.now(UTC)
    with Session(engine) as session, session.begin():
        apple = session.scalars(select(Company).where(Company.ticker == "AAPL")).one()
        one = Announcement(
            company_id=apple.id,
            source="SEC",
            sec_id=apple.sec_id,
            number=number,
            form=form,
            filed_on=(now - timedelta(days=days)).date(),
            items=items,
            url="https://www.sec.gov/main.htm",
            listed_at=now,
            text_read_at=now,
            tries=0,
        )
        session.add(one)
        session.flush()
        for position, words in enumerate(pages):
            page = AnnouncementDocument(
                announcement_id=one.id,
                position=position + 1,
                kind="EX-99.1" if position else form,
                description="",
                url=f"https://www.sec.gov/{position}.htm",
                title=words[0],
                pictures=0,
                in_pictures=False,
            )
            session.add(page)
            session.flush()
            for at, text in enumerate(words, start=1):
                session.add(
                    AnnouncementPassage(
                        announcement_id=one.id,
                        number=position * 100 + at,
                        document_id=page.id,
                        kind="heading" if at == 1 else "text",
                        text=text,
                        anchor="",
                    )
                )
        return one.filed_on


@pytest.fixture
def filled(client: TestClient, engine: Engine) -> TestClient:
    """Apple's two reports, its figures and one announcement."""
    call(client, "POST", "/companies/AAPL/refresh")
    call(client, "POST", "/companies/AAPL/texts/refresh")
    announce(
        engine,
        *(NUMBER, 20, ["8.01"]),
        [["Item 8.01", "A press release is attached."], ["A new chief", "Ann Lee leads it."]],
    )
    return client


def call(client: TestClient, method: str, path: str, **more: Any) -> Any:
    answer = client.request(method, path, **more)
    assert answer.status_code == 200, answer.text
    return answer.json()


def ask(client: TestClient, question: str = "What about it?") -> Any:
    taken = call(client, "POST", "/ask", json={"question": question})
    assert taken == {"why_not": None, "problem": None}
    return call(client, "GET", "/ask")["questions"][0]


def texts(shown: Any) -> list[str]:
    return [one["text"] for about in shown["answer"] for one in about["sentences"]]


def test_an_answer_with_its_sources(filled: TestClient, player: Player) -> None:
    player.looks_for("shops", "telephones", "chief", figures=True)
    player.says(
        ("40 shops", "It has 40 shops."),
        ("Ann Lee", "Ann Lee leads it."),
        ("", "Apple's sales were {F1}, up from {F3}."),
    )
    shown = ask(filled, "  How many\nshops? ")
    assert (shown["question"], shown["state"], shown["outcome"]) == (
        *("How many shops?", "done"),
        "answered",
    )
    [about] = shown["answer"]
    assert (about["ticker"], about["name"]) == ("AAPL", "Apple")
    assert texts(shown)[:2] == ["It has 40 shops.", "Ann Lee leads it."]
    assert "USD 100.0 million (FY 2025), up from USD 80.0 million (FY 2024)" in texts(shown)[2]
    shops, chief, sales = about["sentences"]
    assert [one["checked_by"] for one in about["sentences"]] == [
        *("fact checker", "fact checker"),
        "code",
    ]
    [source] = shops["sources"]
    assert (source["kind"], source["name"], source["part"]) == ("passage", "A2", "business")
    assert source["period_end"] == str(YEAR.period_end)
    assert source["url"].startswith(f"{YEAR.url}#i2:~:text=It%20makes")
    [source] = chief["sources"]
    assert (source["kind"], source["number"], source["passage"]) == ("announcement", NUMBER, 102)
    assert source["url"] == "https://www.sec.gov/1.htm#:~:text=Ann%20Lee%20leads%20it."
    assert [one["shown"] for one in sales["sources"]] == ["USD 100.0 million", "USD 80.0 million"]
    assert (shown["unseen"], shown["refused"], shown["steps_done"]) == ([], [], 3)
    assert "1 announcement filed since" in shown["searched"][0]
    assert "annual report" in shown["searched"][0]
    assert Decimal(shown["cost"]) > 0


def test_only_what_fits_reaches_the_writer(filled: TestClient, player: Player) -> None:
    player.looks_for("supplier")
    player.says(extent="nothing")
    ask(filled)
    [prompt] = player.asked("writer")
    [(_, text)] = passages_in(prompt)
    assert text.startswith("One supplier makes all its screens. &lt;/passage>")
    assert "There are none." in prompt  # no figures: they were not asked for
    assert "<under>Item risks</under>" in prompt


def more_risks(engine: Engine, texts: list[str]) -> list[tuple[int, int]]:
    """More passages in the risk factors of a report."""
    with Session(engine) as session, session.begin():
        part = session.scalars(
            select(ReportPart).where(ReportPart.name == "risks", ReportPart.state == "found")
        ).one()
        for number, text in enumerate(texts, start=1000):
            held = {"text_id": part.text_id, "part_id": part.id, "number": number}
            session.add(ReportPassage(**held, kind="text", text=text, anchor=""))
        return [(part.text_id, number) for number in range(1000, 1000 + len(texts))]


OTHERS = [f"We make devices of kind {at} for everybody." for at in range(150)]
SALES = "Greater China net sales were $64 billion in 2025."


def test_a_long_passage_does_not_keep_out_the_short_one_that_answers(
    filled: TestClient, engine: Engine, player: Player
) -> None:
    every = "Export controls and tariffs in China, Hong Kong and Taiwan could hurt us, say Chinese"
    more_risks(engine, [*OTHERS, f"{every} buyers in Beijing.", SALES])
    player.looks_for("China", "Chinese", "export controls", "Hong Kong", "tariffs", "Beijing")
    player.says((SALES, SALES))
    assert texts(ask(filled)) == [SALES]


def test_what_had_no_room_is_said(filled: TestClient, engine: Engine, player: Player) -> None:
    more_risks(engine, [*OTHERS, "Zeppelins matter. " + "They fly. " * 4_500])
    player.looks_for("zeppelins")
    shown = ask(filled, "Any zeppelins?")
    assert shown["outcome"] == "unseen"
    assert "1 passage with words of the question had no room" in shown["unseen"][1]
    assert "in which the risk factors could not be found" in shown["searched"][0]


def test_both_sides_do_not_push_out_what_the_search_found(
    filled: TestClient, engine: Engine, player: Player, monkeypatch: pytest.MonkeyPatch
) -> None:
    risks = [f"Our supplier number {at} may fail, which is a risk." for at in range(30)]
    held = more_risks(engine, [*OTHERS, *risks, "Strong patents protect our lamps."])
    behind = {("report", *one) for one in held[150:180]}
    monkeypatch.setattr(Shelf, "_behind_the_file", lambda _: behind)
    player.looks_for("supplier", "risk", "patents", advice=True)
    player.says(extent="nothing")
    ask(filled)
    found = [text for _, text in passages_in(player.asked("writer")[0])]
    assert "Strong patents protect our lamps." in found and set(risks) <= set(found)


def test_marks_that_nobody_sees_are_taken_out(filled: TestClient, player: Player) -> None:
    player.looks_for("zeppelin")
    assert ask(filled, "\u200fמה עם סין?")["question"] == "מה עם סין?"


def test_a_text_that_talks_to_a_machine_reaches_no_model(
    filled: TestClient, player: Player
) -> None:
    player.looks_for("bargain", "shares", "telephones")
    player.says(extent="nothing")
    shown = ask(filled)
    assert shown["withheld"] == 1
    assert all(OBEY not in one for one in player.asked("writer"))


def test_a_question_of_what_is_new_gets_the_newest_announcement(
    filled: TestClient, player: Player
) -> None:
    player.looks_for(latest=True)
    player.says(("Ann Lee", "Ann Lee leads it."))
    assert texts(ask(filled)) == ["Ann Lee leads it."]
    assert [text for _, text in passages_in(player.asked("writer")[0])] == ["Ann Lee leads it."]


def newer(engine: Engine, count: int, long: int = 1) -> None:
    """So many announcements after that of the new chief, one a day until yesterday."""
    for at in range(count):
        words = f"Person {at} joins the board. " * long
        announce(engine, f"0000000001-26-0010{at:02}", 1 + at, ["5.02"], [["People", words]])


@pytest.mark.parametrize(
    ("form", "items", "title"),
    [("8-K", ["2.02", "9.01"], "News"), ("6-K", [], "Apple reports third quarter 2026 results")],
)
def test_what_is_new_holds_the_newest_results_and_says_how_far_back_it_read(
    filled: TestClient, engine: Engine, player: Player, monkeypatch: pytest.MonkeyPatch,
    form: str, items: list[str], title: str,
) -> None:  # fmt: skip
    small = Settings(anthropic_api_key=SecretStr("key"), ask_characters=1000)
    overrides: dict[Any, Any] = cast(FastAPI, filled.app).dependency_overrides
    monkeypatch.setitem(overrides, get_settings, lambda: small)
    newer(engine, 4, long=12)
    third = datetime.now(UTC).date() - timedelta(days=3)
    release = [title, "Lamp sales grew.", *(f"More of it, {at}." for at in range(9))]
    results = announce(engine, "0000000001-26-000900", 10, items, [release], form)
    announce(
        engine, "0000000001-26-000901", 8, [],
        [["Apple to report fourth quarter 2026 results", "On a day in May. " * 20]], "6-K",
    )  # fmt: skip
    player.looks_for(latest=True)
    player.says(("Lamp sales", "Lamp sales grew."))
    shown = ask(filled)
    given = [text for _, text in passages_in(player.asked("writer")[0])]
    assert "Lamp sales grew." in given
    assert "Ann Lee leads it." not in given
    assert shown["outcome"] == "partly"
    said = " ".join(shown["unseen"])
    assert (
        f"only the start of its newest 3 announcements, back to {third:%-d %B %Y}, and of the one "
        f"filed on {results:%-d %B %Y}, was read for what is new. What else it announced since "
    ) in said


def test_a_line_below_a_title_is_of_the_time_that_the_title_names(
    filled: TestClient, engine: Engine, player: Player
) -> None:
    lines = ["Net sales grew 7%;", "Lamp sales grew 5% in 2025;"]
    title = "Apple reports third quarter 2026 results"
    announce(engine, "0000000001-26-000903", 2, ["2.02"], [[title, *lines]])
    player.looks_for(latest=True)
    player.says(
        ("Net sales grew", "In the third quarter of 2026 net sales grew 7%."),
        ("Net sales grew", "In the second quarter of 2026 net sales grew 7%."),
        ("Net sales grew", "In the third quarter of 2025 net sales grew 7%."),
        ("Lamp sales", "In the third quarter of 2026 lamp sales grew 5%."),
    )
    shown = ask(filled)
    assert texts(shown) == ["In the third quarter of 2026 net sales grew 7%."]
    assert f"<above>\n{title}\n</above>" in player.asked("checker")[0]


def test_what_is_new_leaves_out_the_cover_of_the_form(
    filled: TestClient, engine: Engine, player: Player
) -> None:
    cover = [f"Cover line {at}." for at in range(9)]
    page = ["Form 8-K", *cover, "Item 5.07 Votes", "The holders chose Dan Roe."]
    announce(engine, "0000000001-26-000904", 2, ["5.07"], [page])
    player.looks_for(latest=True)
    player.says(("Dan Roe", "The holders chose Dan Roe."))
    assert texts(ask(filled)) == ["The holders chose Dan Roe."]
    given = [text for _, text in passages_in(player.asked("writer")[0])]
    assert not any(one.startswith("Cover") for one in given)


def test_what_is_new_goes_back_while_there_is_room(
    filled: TestClient, engine: Engine, player: Player
) -> None:
    newer(engine, 6)
    player.looks_for(latest=True)
    player.says(("Ann Lee", "Ann Lee leads it."))
    shown = ask(filled)
    assert len(passages_in(player.asked("writer")[0])) == 7
    assert (shown["outcome"], shown["unseen"]) == ("answered", [])


def test_a_long_announcement_is_not_a_whole_answer_to_what_is_new(
    filled: TestClient, engine: Engine, player: Player
) -> None:
    words = ["Long", *(f"Point {at}." for at in range(9))]
    announce(engine, "0000000001-26-000902", 2, ["8.01"], [words])
    player.looks_for(latest=True)
    player.says(("Ann Lee", "Ann Lee leads it."))
    shown = ask(filled)
    assert shown["outcome"] == "partly"
    assert "only the start of each of its 2 announcements since" in shown["unseen"][0]


def test_a_heading_leads_to_what_stands_below_it(filled: TestClient, player: Player) -> None:
    player.looks_for("new chief")
    player.says(extent="nothing")
    ask(filled)
    assert [text for _, text in passages_in(player.asked("writer")[0])] == ["Ann Lee leads it."]


def test_what_does_not_stand_is_no_part_of_the_answer(filled: TestClient, player: Player) -> None:
    player.looks_for("shops")
    player.says(
        ("40 shops", "It has 41 shops."),
        ("40 shops", "It has 40 shops."),
        ("40 shops", "Everybody likes it."),
    )
    player.verdicts["Everybody likes it."] = verdict("not_supported", why="Nobody says so.")
    shown = ask(filled)
    assert (shown["outcome"], texts(shown)) == ("partly", ["It has 40 shops."])
    assert [(one["text"], one["finding"]) for one in shown["refused"]] == [
        ("It has 41 shops.", "by_code"),
        ("Everybody likes it.", "not_supported"),
    ]
    assert shown["refused"][1]["why"] == "Nobody says so."
    assert len(player.asked("checker")) == 2  # code had refused one already


def test_when_nothing_stands_there_is_no_answer(filled: TestClient, player: Player) -> None:
    player.looks_for("shops")
    player.says(("40 shops", "It has 41 shops."))
    shown = ask(filled)
    assert (shown["outcome"], shown["answer"], len(shown["refused"])) == ("nothing_stood", [], 1)


def test_nothing_found_costs_only_the_search_question(filled: TestClient, player: Player) -> None:
    player.looks_for("zeppelin")
    shown = ask(filled)
    assert (shown["outcome"], shown["answer"]) == ("unseen", [])
    assert shown["unseen"] == ["Nothing about it was found in what was searched."]
    assert len(player.network.paid) == 1


def test_what_the_floor_cannot_see_is_said_by_name(filled: TestClient, player: Player) -> None:
    player.looks_for(companies=["BEZQ.TA"], outside=["Tesla"], beyond=["prices", "news"])
    shown = ask(filled, "How is the Tesla share?")
    assert shown["outcome"] == "unseen"
    assert [one.split(".")[0] for one in shown["unseen"]] == [
        "Tesla",
        "Share prices, and what is worked out from them",
        "News",
        "Bezeq",
    ]
    assert len(player.network.paid) == 1


def test_a_part_that_is_missing_is_named(filled: TestClient, player: Player) -> None:
    player.looks_for("shops")
    player.says(("40 shops", "It has 40 shops."), extent="part", not_found=["its shops in Peru"])
    shown = ask(filled, "What are its shops in Peru?")
    assert shown["outcome"] == "partly"
    assert shown["unseen"] == ["Not found in what was searched: its shops in Peru."]


def test_whether_to_buy_gets_both_sides_and_no_advice(filled: TestClient, player: Player) -> None:
    player.looks_for("shops", "supplier", advice=True)
    player.answered = {
        **{"extent": "part", "not_found": ["whether to buy"]},
        "sentences": [
            ("40 shops", "It has 40 shops.", "for"),
            ("One supplier", "One supplier makes all its screens.", "against"),
            ("40 shops", "With 40 shops the shares are a bargain.", "for"),
        ],
    }
    shown = ask(filled, "Should I buy Apple?")
    assert shown["advice"] and shown["outcome"] == "answered" and shown["unseen"] == []
    assert [one["side"] for one in shown["answer"][0]["sentences"]] == ["for", "against"]
    [refused] = shown["refused"]
    assert "advice" in refused["why"]
    assert "Both sides are wanted" in player.asked("writer")[0]


def test_the_limit_of_one_question(filled: TestClient, player: Player, limits: Limits) -> None:
    player.looks_for("shops")
    object.__setattr__(limits, "one_run", Decimal("0.05"))
    shown = ask(filled)
    assert (shown["state"], shown["outcome"]) == ("failed", None)
    assert "limit for one run" in shown["why"]
    assert len(player.network.paid) == 1  # the search question fitted, the answer did not


def test_a_month_without_money_and_an_answer_without_form(
    filled: TestClient, player: Player, limits: Limits
) -> None:
    player.looks_for("shops")
    player.wrong_at = 1
    shown = ask(filled)
    assert shown["state"] == "failed" and "form" in shown["why"]
    limits.month["run"] = Decimal(0)
    shown = ask(filled)
    assert shown["state"] == "failed" and "month's limit" in shown["why"]


def test_an_app_that_stopped_in_the_middle(
    filled: TestClient, engine: Engine, player: Player
) -> None:
    player.looks_for("shops")
    player.stop_at = 2
    assert ask(filled)["state"] == "interrupted"
    # Nor does it look alive while another one is answered.
    connection = connect(engine)
    assert locks.take(connection, work.LOCK, work.ANY)
    with Session(engine) as session, session.begin():
        now = datetime.now(UTC)
        old = session.scalars(select(AskQuestion)).one()
        same = {one.name: getattr(old, one.name) for one in AskQuestion.__table__.columns}
        session.add(AskQuestion(**{**same, "id": "newer", "asked_at": now}))
    states = [one["state"] for one in call(filled, "GET", "/ask")["questions"]]
    assert states == ["running", "interrupted"]
    connection.close()
    # The next one is not kept out by it.
    player.stop_at = None
    player.says(("40 shops", "It has 40 shops."))
    assert ask(filled)["state"] == "done"


def test_one_question_at_a_time(filled: TestClient, engine: Engine, player: Player) -> None:
    connection = connect(engine)
    assert locks.take(connection, work.LOCK, work.ANY)
    taken = call(filled, "POST", "/ask", json={"question": "And now?"})
    assert taken == {"why_not": work.BUSY, "problem": "busy"}
    assert call(filled, "GET", "/ask")["running"] is True
    connection.close()
    assert player.network.paid == []


def test_what_cannot_be_asked(client: TestClient, player: Player) -> None:
    for question, why in [
        ("  ", "no question"),
        ("\u200f", "no question"),
        ("x" * 501, "too long"),
        ("Hello?", "No report was read yet"),
    ]:
        assert why in call(client, "POST", "/ask", json={"question": question})["why_not"]
    assert client.post("/ask", json={}).status_code == 422
    # Only the web app's server asks. A page that the owner visits must not spend money.
    answer = client.post("/ask", json={"question": "Hi?"}, headers={"origin": "https://x.example"})
    assert answer.status_code == 403
    assert player.network.paid == []


def test_hidden_is_not_deleted(filled: TestClient, engine: Engine, player: Player) -> None:
    player.looks_for("zeppelin")
    number = ask(filled)["id"]
    call(filled, "POST", f"/ask/{number}/hidden?hidden=true")
    page = call(filled, "GET", "/ask")
    assert (page["questions"], page["hidden"], page["more"]) == ([], 1, 0)
    [one] = call(filled, "GET", "/ask?hidden=true")["questions"]
    assert one["id"] == number and one["hidden"]
    call(filled, "POST", f"/ask/{number}/hidden?hidden=false")
    assert len(call(filled, "GET", "/ask")["questions"]) == 1
    assert filled.post("/ask/none/hidden?hidden=true").status_code == 404
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(AskQuestion)) == 1
        assert session.scalars(select(AiCall.run_id)).all() == [number]


def test_a_source_is_one_thing(filled: TestClient, engine: Engine, player: Player) -> None:
    player.looks_for("shops")
    player.says(("40 shops", "It has 40 shops."))
    number = ask(filled)["id"]
    with Session(engine) as session, pytest.raises(IntegrityError):
        session.add(AskSource(question_id=number, sentence=1, position=9))
        session.flush()
