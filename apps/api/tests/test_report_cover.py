"""What the first page of a report says about the shares. The pages here are invented."""

from __future__ import annotations

from pathlib import Path

import pytest

from floor.sources.company_reports import Security
from floor.sources.report_cover import Stands, cover_of, kinds_of, share_of, stands_for


def fact(name: str, context: str, text: str, kind: str = "nonNumeric", more: str = "") -> str:
    return f'<ix:{kind} contextRef="{context}" name="dei:{name}" {more}>{text}</ix:{kind}>'


COUNT = "EntityCommonStockSharesOutstanding"


def test_each_name_with_its_own_sign_and_all_shares_together() -> None:
    page = (
        fact("Security12bTitle", "a", "<span>Class A&#160;Common\n Stock</span>, $0.01")
        + fact("TradingSymbol", "b", "EX.B")
        + fact("Security12bTitle", "b", "Class B Common Stock")
        + fact("TradingSymbol", "a", "EX.A")
        + fact("Security12bTitle", "c", "Notes due 2030")  # without a sign
        + fact(COUNT, "d", "1,200", "nonFraction", 'scale="3"')
        + fact(COUNT, "e", "34", "nonFraction")
        + fact(COUNT, "e", "34", "nonFraction")  # the same once more
    )
    cover = cover_of(page.encode())
    assert cover.securities == (
        Security("EX.A", "Class A Common Stock, $0.01"),
        Security("EX.B", "Class B Common Stock"),
    )
    assert cover.shares == 1_200_034


@pytest.mark.parametrize("count", ["", "none", "1.5 million", "1.234"])
def test_a_number_of_shares_that_is_not_understood_is_none(count: str) -> None:
    page = fact(COUNT, "d", "5", "nonFraction") + fact(COUNT, "e", count, "nonFraction")
    assert cover_of(page.encode()).shares is None
    assert cover_of(b"<html><p>No marks: Common Stock, EX</p></html>").shares is None


@pytest.mark.parametrize(
    ("title", "stands"),
    [
        ("Common Stock, $0.00001 par value per share", "one"),
        ("Ordinary Shares, par value NIS 0.01 per share", "one"),
        ("Common Shares of Beneficial Interest", "one"),
        ("Class A Shares", "one"),
        ("American Depositary Shares, each representing one Ordinary Share", "one"),
        ("American Depositary Shares, each representing one (1) Class A ordinary share", "one"),
        ("ADSs, each of which represents 1 fully paid ordinary share", "one"),
        ("American Depositary Shares, each representing five Common Shares", "several"),
        ("American Depositary Shares, each representing 10 ordinary shares", "several"),
        ("American depositary shares, each representing one-half of one ordinary share", "several"),
        ("American Depositary Shares, each representing one tenth of one share", "several"),
        ("American Depositary Shares, each representing 1/5 of an ordinary share", "several"),
        ("American Depositary Shares, each representing 1.5 ordinary shares", "several"),
        ("American Depositary Receipts, each representing one B Share", "one"),
        ("American Depositary Shares each representing one hundred ordinary shares", "several"),
        ("ADSs, each representing one thousand Class A ordinary shares", "several"),
        ("ADSs, each representing one and one-half ordinary shares", "several"),
        ("ADSs, each representing one twenty-fifth ordinary share", "several"),
        ("ADSs (each representing one EXAMPLE PLC ordinary share)", "unknown"),
        ("American Depositary Shares each represented", "unknown"),
        ("Shares", "one"),
        # Several of them together stand for one share, or each for more than one thing.
        *(
            (title, "unknown")
            for title in (
                "American Depositary Shares, two of which represent one ordinary share",
                "American Depositary Shares, each two representing one ordinary share",
                "American Depositary Shares (every five of which represents one ordinary share)",
                "American Depositary Shares, eight ADSs represent one ordinary share",
                "American Depositary Shares, 2 ADSs representing 1 Class A ordinary share",
                "ADSs, each representing one ordinary share and one preferred share",
                "Common Stock Purchase Warrants",
                "Common Stock and Preferred Stock Purchase Rights",
                "Class A Ordinary Shares, each whole one exercisable for cash",
            )
        ),
        (
            "ADSs, each represents 5 ordinary shares; underlying represents one ordinary share",
            "several",
        ),
        # As real first pages write it.
        (
            "American Depositary Shares (evidenced by Depositary Receipts) each representing one"
            " ordinary share of the nominal amount of 3 1/2 pence each",
            "one",
        ),
        ("American Depositary Shares (each representing one B share)", "one"),
        ("American Depositary Shares each representing 1 share", "one"),
        ("American Depositary Shares, each representing one share of Common Stock", "one"),
        ("ADSs, each representing one common share of Example, without par value", "one"),
        ("Ordinary Shares of 25¢ each", "one"),
        ("Common Units representing limited partner interests", "one"),
        ("American Depositary Shares", "unknown"),
        ("Preferred Stock Purchase Rights", "unknown"),
        ("Units, each of one share of common stock and one warrant", "unknown"),
        ("Warrants to purchase common stock", "unknown"),
        ("4.25% Notes due 2030", "unknown"),
    ],
)
def test_what_one_share_stands_for(title: str, stands: Stands) -> None:
    assert stands_for(title) == stands


def test_the_share_is_found_by_its_sign() -> None:
    two = (Security("EX.A", "Class A Common Stock"), Security("EX.B", "Class B Common Stock"))
    found = [share_of(ticker, two, False) for ticker in ("EX-B", "EX", "EXB.TA")]
    assert found == ["one", "unknown", "one"]
    assert kinds_of(two) == 2
    assert kinds_of((Security("EX.A", "Common Stock"), Security("EX.B", "Common Stock"))) == 2
    depositary = Security("EX", "American Depositary Shares, each representing two ordinary shares")
    own = Security("EX", "Ordinary Shares, not for trading")
    assert share_of("EX", (depositary,), True) == "several"
    assert share_of("EX", (depositary, own), True) == "unknown"  # two answers
    assert kinds_of((depositary, own)) == 1


TITLE, SIGN = "Security12bTitle", "TradingSymbol"
OWN = fact(TITLE, "a", "Common Shares") + fact(SIGN, "a", "EX")
LISTED = "<p>*Not for trading, but only in connection with the listing of ADSs.</p>"
UNSIGNED = fact(TITLE, "b", "American Depositary Shares, each representing ten Common Shares")
CONTENTS = "<p>C. Other securities 119 D. American Depositary Shares 119 PART II</p>"
ANOTHER = "<p>A page of the yearly report, which comes first in this file.</p>" * 500
NESTED = fact(TITLE, "b", "ADSs, " + fact(TITLE, "a", "Ordinary shares"), more='x="1"') + (
    fact(SIGN, "b", fact(SIGN, "a", "EX"))
)
BANK = "<p>Depositary Shares, each representing a 1/400th interest in a share of Preferred</p>"


@pytest.mark.parametrize(
    ("page", "stands"),
    [
        (OWN, "one"),
        # The sign stands beside the company's own share, and the text names another one.
        (OWN + LISTED, "unknown"),
        (OWN + UNSIGNED, "unknown"),
        (f"<ix:header><p>ADS</p></ix:header>{OWN}{BANK}", "one"),
        (OWN + "<p>Page 2.</p>" * 2000 + LISTED, "one"),  # far behind the first page
        (OWN + CONTENTS, "one"),
        (OWN + CONTENTS + LISTED, "unknown"),
        (OWN + "<p>Depositary Receipts, each for five Common Shares</p>", "unknown"),
        (ANOTHER + OWN + LISTED, "unknown"),
        (NESTED, "unknown"),
        (OWN.replace("Common", "<span>Comm</span><span>on</span>"), "one"),
        (fact(TITLE, "a", "ADSs, each representing one share") + fact(SIGN, "a", "EX"), "one"),
    ],
)
def test_the_words_of_the_first_page_count_too(page: str, stands: Stands) -> None:
    cover = cover_of(page.encode())
    assert share_of("EX", cover.securities, cover.depositary) == stands


def test_an_odd_page_takes_no_time() -> None:
    page = b'<ix:nonNumeric name="dei:TradingSymbol" contextRef="a">' * 20_000
    assert cover_of(page).shares is None
    assert cover_of(b"<ix:nonNumeric " + b" dei:" * 300_000).shares is None
    assert cover_of(page + b"</ix:nonNumeric>" * 20_000).securities == ()
    assert not cover_of(b"<ix:header>" * 100_000).depositary
    assert not cover_of(b"Depositary share represents " * 100_000).depositary
    assert cover_of(b"<ix:nonNumeric " * 100_000).shares == cover_of(b"").shares


def test_the_first_page_of_every_sample_is_read() -> None:
    """Also where a mark is closed on the next line, as in these files."""
    pages = sorted((Path(__file__).parent / "samples").glob("report-*.htm"))
    found = [cover_of(page.read_bytes()) for page in pages]
    assert len(found) == 3
    assert all(cover.securities and cover.shares for cover in found)
