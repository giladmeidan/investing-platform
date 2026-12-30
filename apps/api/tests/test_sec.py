"""Asking the SEC, against a small server on this computer."""

from __future__ import annotations

import gzip
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from floor.core.settings import Settings
from floor.sources.company_reports import SourceError
from floor.sources.sec import SecReports
from floor.sources.web import Pace

SAMPLES = Path(__file__).parent / "samples"
CONTACT = "reader@floor.example"

type Reply = Callable[[BaseHTTPRequestHandler], None]


class Sec(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.asked: list[tuple[str, str | None]] = []
        self.reply: Reply = samples


class Handler(BaseHTTPRequestHandler):
    server: Sec

    def do_GET(self) -> None:
        self.server.asked.append((self.path, self.headers["User-Agent"]))
        self.server.reply(self)

    def log_message(self, *args: object) -> None:
        pass


def send(handler: BaseHTTPRequestHandler, status: int, body: bytes = b"", **headers: str) -> None:
    handler.send_response(status)
    for name, value in {"Content-Length": str(len(body)), **headers}.items():
        handler.send_header(name.replace("_", "-"), value)
    handler.end_headers()
    handler.wfile.write(body)


def samples(handler: BaseHTTPRequestHandler) -> None:
    kind, number = handler.path.removesuffix(".json").rsplit("/", 1)
    name = f"{kind.rsplit('/', 1)[-1]}-{number.removeprefix('CIK')}.json"
    send(handler, 200, gzip.compress((SAMPLES / name).read_bytes()), Content_Encoding="gzip")


@pytest.fixture
def sec() -> Iterator[Sec]:
    server = Sec()
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
    thread.start()
    yield server
    server.shutdown()
    thread.join()
    server.server_close()


def reader(sec: Sec, **changes: object) -> SecReports:
    settings = {
        "sec_contact": CONTACT,
        "sec_url": f"http://127.0.0.1:{sec.server_port}",
        "sec_timeout_seconds": 0.5,
        "sec_requests_per_second": 4.9,
        **changes,
    }
    return SecReports(Settings.model_validate(settings))


def problem_of(source: SecReports) -> SourceError:
    with pytest.raises(SourceError) as caught:
        source.read(320193)
    assert CONTACT not in str(caught.value)
    return caught.value


def test_two_requests_that_say_who_is_asking(sec: Sec) -> None:
    assert reader(sec).read(320193).company == "Apple Inc."
    assert sec.asked == [
        ("/submissions/CIK0000320193.json", f"research-floor {CONTACT}"),
        ("/api/xbrl/companyfacts/CIK0000320193.json", f"research-floor {CONTACT}"),
    ]


@pytest.mark.parametrize(
    "contact", ["", "  ", "me", "a@b.example\r\nX: y", "a@", "\u00e9@b.example"]
)
def test_without_a_contact_nothing_is_asked(sec: Sec, contact: str) -> None:
    assert problem_of(reader(sec, sec_contact=contact)).problem == "no_contact"
    assert sec.asked == []


def test_a_name_may_stand_beside_the_address(sec: Sec) -> None:
    reader(sec, sec_contact=f"Floor Reader {CONTACT}").read(320193)
    assert sec.asked[0][1] == f"research-floor Floor Reader {CONTACT}"


def test_the_contact_is_not_in_the_printed_settings() -> None:
    assert CONTACT not in repr(Settings(sec_contact=CONTACT))


@pytest.mark.parametrize(
    ("status", "problem"),
    [(403, "refused"), (429, "refused"), (500, "unreachable"), (503, "unreachable"), (400, "odd")],
)
def test_a_refusal_is_not_tried_again(sec: Sec, status: int, problem: str) -> None:
    sec.reply = lambda handler: send(handler, status)
    assert problem_of(reader(sec)).problem == problem
    assert len(sec.asked) == 1


def test_the_contact_does_not_follow_a_redirect(sec: Sec) -> None:
    sec.reply = lambda handler: send(handler, 302, Location="/elsewhere")
    assert problem_of(reader(sec)).problem == "odd"
    assert len(sec.asked) == 1


def test_a_company_the_sec_does_not_know(sec: Sec) -> None:
    sec.reply = lambda handler: send(handler, 404)
    assert problem_of(reader(sec)).problem == "unknown_company"


def test_a_company_without_figures_still_has_reports(sec: Sec) -> None:
    sec.reply = lambda handler: (
        send(handler, 404) if "companyfacts" in handler.path else samples(handler)
    )
    reading = reader(sec).read(320193)
    assert reading.coverage == "none"
    assert reading.reports


def silent(handler: BaseHTTPRequestHandler) -> None:
    time.sleep(1)


def drip(handler: BaseHTTPRequestHandler) -> None:
    """Never silent for long, and never done."""
    handler.send_response(200)
    handler.send_header("Content-Length", "1000")
    handler.end_headers()
    for _ in range(20):
        try:
            handler.wfile.write(b" ")
        except OSError:
            return
        time.sleep(0.1)


def cut_off(handler: BaseHTTPRequestHandler) -> None:
    handler.send_response(200)
    handler.send_header("Content-Length", "1000")
    handler.end_headers()
    handler.wfile.write(b'{"cik": 320193')


def broken_packing(handler: BaseHTTPRequestHandler) -> None:
    send(handler, 200, gzip.compress(b"{}" * 99)[:-12], Content_Encoding="gzip")


@pytest.mark.parametrize(
    ("reply", "problem"),
    [
        (silent, "unreachable"),
        (drip, "unreachable"),
        (cut_off, "odd"),
        (broken_packing, "odd"),
        (lambda handler: send(handler, 200, b"<html>Busy</html>"), "odd"),
        (lambda handler: send(handler, 200), "odd"),
    ],
)
def test_slow_and_broken_answers(sec: Sec, reply: Reply, problem: str) -> None:
    sec.reply = reply
    assert problem_of(reader(sec)).problem == problem


def test_an_answer_that_is_too_large(sec: Sec) -> None:
    small = reader(sec, sec_max_bytes=1000)
    assert problem_of(small).problem == "odd"  # by what it unpacks to
    sec.reply = lambda handler: send(handler, 200, b" " * 100_000)
    assert problem_of(small).problem == "odd"


def test_nobody_there() -> None:
    source = SecReports(Settings(sec_contact=CONTACT, sec_url="http://127.0.0.1:1"))
    assert problem_of(source).problem == "unreachable"


def test_the_pace_holds_for_everyone_together() -> None:
    pace = Pace(per_second=50)
    started = time.monotonic()
    threads = [threading.Thread(target=pace.wait) for _ in range(11)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert time.monotonic() - started >= 10 / 50


@pytest.mark.parametrize("rate", [0, 9, 10])
def test_the_pace_cannot_be_set_near_the_secs_limit(rate: float) -> None:
    with pytest.raises(ValueError, match="sec_requests_per_second"):
        Settings(sec_requests_per_second=rate)


# --- The text of a report

REPORT = "Archives/edgar/data/320193/000032019326000026/aapl-20260926.htm"


def text_reader(sec: Sec, **changes: object) -> SecReports:
    return reader(sec, sec_archive_url=f"http://127.0.0.1:{sec.server_port}", **changes)


def report_page(handler: BaseHTTPRequestHandler) -> None:
    body = (SAMPLES / "report-000032019326000026.htm").read_bytes()
    send(handler, 200, gzip.compress(body), Content_Encoding="gzip")


def test_a_report_is_asked_for_in_the_archive_with_the_contact(sec: Sec) -> None:
    sec.reply = report_page
    text = text_reader(sec).text("10-K", f"https://www.sec.gov/{REPORT}")
    assert [part.state for part in text.parts] == ["found"] * 3
    assert sec.asked == [(f"/{REPORT}", f"research-floor {CONTACT}")]


@pytest.mark.parametrize(
    "url",
    [
        "https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm",
        f"https://elsewhere.example/{REPORT}",
        f"http://www.sec.gov/{REPORT}",
        f"https://www.sec.gov/{REPORT}?x=1",
        "https://www.sec.gov/Archives/edgar/data/1/000032019326000026/../../x.htm",
    ],
)
def test_nothing_but_a_report_in_the_archive_is_asked_for(sec: Sec, url: str) -> None:
    with pytest.raises(SourceError) as caught:
        text_reader(sec).text("10-K", url)
    assert (caught.value.problem, sec.asked) == ("odd", [])


@pytest.mark.parametrize(
    ("reply", "problem"),
    [
        (lambda handler: send(handler, 403), "refused"),
        (lambda handler: send(handler, 404), "odd"),
        (lambda handler: send(handler, 200, b"x" * 5000), "odd"),
        (lambda handler: send(handler, 200, b"<html><p>cut"), "odd"),
        (lambda handler: send(handler, 200, b""), "odd"),
        (silent, "unreachable"),
    ],
)
def test_a_report_that_does_not_come(sec: Sec, reply: Reply, problem: str) -> None:
    sec.reply = reply
    with pytest.raises(SourceError) as caught:
        text_reader(sec, sec_report_max_bytes=4000).text("10-K", f"https://www.sec.gov/{REPORT}")
    assert caught.value.problem == problem
    assert CONTACT not in str(caught.value)
    assert len(sec.asked) == 1


def test_figures_and_texts_share_one_pace(sec: Sec) -> None:
    source = text_reader(sec)
    assert source.web.pace is source.archive.pace
