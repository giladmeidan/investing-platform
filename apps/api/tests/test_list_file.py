from pathlib import Path

import pytest

from floor.companies.list_file import ListError, choose_file, read_list

APPLE = "  - { name: Apple, ticker: AAPL, market: US, sec_id: 320193, reports: domestic }"
BEZEQ = "  - { name: Bezeq, ticker: BEZQ.TA, market: IL, reports: none }"
EXAMPLE = Path(__file__).parents[3] / "config/companies.example.yaml"


def write(folder: Path, *lines: str) -> Path:
    path = folder / "list.yaml"
    path.write_text("\n".join(["companies:", *lines]))
    return path


def test_the_example_list_is_read_in_order() -> None:
    companies = read_list(EXAMPLE)
    assert [company.ticker for company in companies] == ["AAPL", "KO", "TSEM", "BEZQ.TA"]
    assert (companies[0].sec_id, companies[3].sec_id) == (320193, None)


def test_a_ticker_that_yaml_takes_for_a_yes_or_no_stays_a_ticker(tmp_path: Path) -> None:
    line = "  - { name: ON Semiconductor, ticker: on, market: US, sec_id: 1, reports: domestic }"
    assert read_list(write(tmp_path, line))[0].ticker == "ON"


@pytest.mark.parametrize(
    ("line", "said"),
    [
        (
            "  - { name: Coca-Cola, market: US, sec_id: 21344, reports: domestic }",
            "line 3 (Coca-Cola): ticker is missing",
        ),
        (
            "  - { name: Coca-Cola, ticker: '', market: US, sec_id: 21344, reports: domestic }",
            "line 3 (Coca-Cola): ticker is empty",
        ),
        (
            "  - { name: Apple again, ticker: aapl, market: US, sec_id: 5, reports: domestic }",
            "line 3 (Apple again): the same company is on line 2 (ticker AAPL)",
        ),
        (
            "  - { name: Apple again, ticker: APC, market: US, sec_id: 320193, reports: domestic }",
            "line 3 (Apple again): the same company is on line 2 (sec_id 320193)",
        ),
        (
            "  - { name: SAP, ticker: SAP, market: DE, sec_id: 1000184, reports: foreign }",
            "line 3 (SAP): market is 'DE', it must be 'US' or 'IL'",
        ),
        (
            "  - { name: SAP, ticker: SAP, market: US, sec_id: abc, reports: foreign }",
            "line 3 (SAP): sec_id is 'abc', which is not valid",
        ),
        (
            "  - { name: SAP, ticker: SAP, market: US, reports: foreign }",
            "line 3 (SAP): sec_id is missing (needed when reports is foreign)",
        ),
        (
            "  - { name: SAP, ticker: SAP, market: US, sec_id: 7, reports: none }",
            "line 3 (SAP): reports is none, so there must be no sec_id",
        ),
        (
            "  - { name: SAP, tiker: SAP, ticker: SAP, market: US, reports: none }",
            "line 3 (SAP): tiker is not a known setting",
        ),
        (
            "  - { name: SAP, ticker: SAP, market: US, sec_id: 99999999999, reports: foreign }",
            "line 3 (SAP): sec_id is '99999999999', which is not valid",
        ),
        (BEZEQ + "\ncompanies:\n" + BEZEQ, "line 4: companies is already on line 1"),
        (
            "  - name: Bezeq\n    ticker: BEZQ.TA\n    name: SAP\n    ticker: SAP",
            "line 5: name is already on line 3",
        ),
        ("  - SAP", "line 3: not a company"),
        ("  - { name: SAP, ticker: ", "line 3: this is not valid YAML"),
    ],
)
def test_a_mistake_is_named_with_its_line(tmp_path: Path, line: str, said: str) -> None:
    with pytest.raises(ListError) as error:
        read_list(write(tmp_path, APPLE, line))
    assert said in str(error.value)


def test_all_mistakes_are_named_at_once(tmp_path: Path) -> None:
    lines = [APPLE, "  - { name: One }", BEZEQ, BEZEQ]
    with pytest.raises(ListError) as error:
        read_list(write(tmp_path, *lines))
    assert "line 3 (One): ticker is missing" in str(error.value)
    assert "line 5 (Bezeq): the same company is on line 4" in str(error.value)


@pytest.mark.parametrize("text", ["", "companies:", "companies: []", "- a", "a: 1", "companies: x"])
def test_a_file_without_companies_is_refused(tmp_path: Path, text: str) -> None:
    path = tmp_path / "list.yaml"
    path.write_text(text)
    with pytest.raises(ListError):
        read_list(path)


def test_the_owners_file_comes_first_then_the_example(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    path, sentence = choose_file("config/companies.local.yaml")
    assert path == Path("config/companies.example.yaml")
    assert "the example, because there is no config/companies.local.yaml" in sentence

    (tmp_path / "config").mkdir()
    (tmp_path / "config/companies.local.yaml").touch()
    path, _ = choose_file("config/companies.local.yaml")
    assert path == Path("config/companies.local.yaml")


def test_a_file_named_in_the_settings_must_be_there() -> None:
    with pytest.raises(ListError, match=r"config/typo\.yaml, but there is no such file"):
        choose_file("config/typo.yaml")
