from pathlib import Path

import pytest

import tasks

GOOD = {
    "id": "T001",
    "title": "One: with a colon",
    "phase": "1",
    "track": "fast",
    "depends": "",
    "status": "planned",
    "branch": "task/T001-one",
    "pr": "",
    "done": "",
    "waits": "",
    "spend": "",
}
SECOND = {"id": "T002", "title": "Two", "branch": "task/T002-two", "depends": "T001"}
DONE = {"status": "done", "pr": "4", "done": "2026-12-31"}


def text(**changes: str) -> str:
    block = "\n".join(f"{key}: {value}".rstrip() for key, value in {**GOOD, **changes}.items())
    return f"---\n{block}\n---\n# T001: One\n"


def found(folder: Path, **files: str) -> list[str]:
    for name, content in files.items():
        (folder / f"{name.replace('_', '-')}.md").write_text(content)
    return tasks.load(folder)[1]


def test_the_real_task_files_are_valid() -> None:
    assert tasks.check(tasks.FOLDER) == 0


def test_the_template_has_the_same_fields() -> None:
    template = tasks.parse("TEMPLATE", (tasks.FOLDER / "TEMPLATE.md").read_text())
    assert list(template.fields) == tasks.FIELDS


def test_a_good_file(tmp_path: Path) -> None:
    assert found(tmp_path, T001_one=text()) == []


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"id": "T009"}, "id is"),
        ({"title": ""}, "title is empty"),
        ({"phase": "one"}, "phase must be"),
        ({"track": "quick"}, "track must be"),
        ({"status": "finished"}, "status must be"),
        ({"branch": "task/T001-two"}, "branch must be"),
        ({"pr": "#4"}, "pr must be"),
        ({"status": "done", "pr": "4"}, "needs pr and done"),
        ({"status": "done", "done": "2026-12-31"}, "needs pr and done"),
        ({**DONE, "done": "31.12.2026"}, "must be a date"),
        ({"done": "2026-12-31"}, "status is not done"),
        ({"status": "blocked"}, "waits"),
        ({"depends": "T007"}, "does not exist"),
        ({"depends": "T001"}, "not an earlier task"),
        ({"owner": "me"}, "unknown line"),
    ],
)
def test_a_broken_block(tmp_path: Path, changes: dict[str, str], message: str) -> None:
    problems = found(tmp_path, T001_one=text(**changes))
    assert any(message in problem and "T001-one.md" in problem for problem in problems), problems


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("# T001\n", "is missing"),
        ("---\nid: T001\n", "is missing"),
        ("---\nid: T001\n---\n", "missing in the block"),
        (text().replace("phase: 1", "phase: 1\nphase: 2"), "twice"),
    ],
)
def test_an_unreadable_block(tmp_path: Path, content: str, message: str) -> None:
    assert message in found(tmp_path, T001_one=content)[0]


def test_two_files_with_one_id(tmp_path: Path) -> None:
    problems = found(tmp_path, T001_one=text(), T001_two=text(branch="task/T001-two"))
    assert problems == ["T001-two.md: id T001 is used twice"]


def test_done_before_what_it_depends_on(tmp_path: Path) -> None:
    assert found(tmp_path, T001_one=text(), T002_two=text(**SECOND)) == []
    problems = found(tmp_path, T002_two=text(**SECOND, **DONE))
    assert problems == ["T002-two.md: is done, but T001 is not"]


def test_an_empty_folder_is_a_failure(tmp_path: Path) -> None:
    assert tasks.check(tmp_path) == 1


def test_the_board(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert found(tmp_path, T001_one=text(**DONE), T002_two=text(**SECOND)) == []
    assert tasks.board(tmp_path) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Open (1)",
        "  T002  planned    fast  Two  (after T001)",
        "Done (1)",
        "  T001  done       fast  One: with a colon  [PR 4]",
    ]
