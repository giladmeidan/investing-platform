"""The task files: `check` says whether their blocks are valid, `board` lists the tasks.

Standard library only, and Python 3.9, so that it runs with a plain `python3`.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

FOLDER = Path(__file__).resolve().parent.parent / "tasks"
FIELDS = ["id", "title", "phase", "track", "depends", "status", "branch"]
FIELDS += ["pr", "done", "waits", "spend"]
STATUSES = ["todo", "planned", "building", "review", "verifying", "done", "blocked"]
NOT_TASKS = {"TEMPLATE.md", "LATER.md"}


class BadTask(ValueError):
    """The file cannot be read as a task."""


@dataclass(frozen=True)
class Task:
    name: str  # the file name without .md
    fields: dict[str, str]
    body: str

    @property
    def depends(self) -> list[str]:
        return [part.strip() for part in self.fields["depends"].split(",") if part.strip()]


def parse(name: str, text: str) -> Task:
    lines = text.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise BadTask("the block between two --- lines at the top is missing")
    end = lines.index("---", 1)
    fields: dict[str, str] = {}
    for line in lines[1:end]:
        key, colon, value = line.partition(":")
        if not colon or key not in FIELDS:
            raise BadTask(f"unknown line in the block: {line!r}")
        if key in fields:
            raise BadTask(f"{key} is there twice")
        fields[key] = value.strip()
    missing = [key for key in FIELDS if key not in fields]
    if missing:
        raise BadTask(f"missing in the block: {', '.join(missing)}")
    return Task(name, fields, "\n".join(lines[end + 1 :]))


def is_date(text: str) -> bool:
    try:
        return date.fromisoformat(text).isoformat() == text
    except ValueError:
        return False


def problems(task: Task) -> list[str]:
    """What is wrong with one task's block, seen alone."""
    f = task.fields
    found = []
    if not re.fullmatch(r"T\d{3}-[a-z0-9]+(-[a-z0-9]+)*", task.name):
        found.append("the file name must look like T001-short-name.md")
    if f["id"] != task.name[:4]:
        found.append(f"id is {f['id']!r}, the file name says {task.name[:4]}")
    if not f["title"]:
        found.append("title is empty")
    if not re.fullmatch(r"[1-9]\d*", f["phase"]):
        found.append("phase must be a number")
    if f["track"] not in ("fast", "full"):
        found.append("track must be fast or full")
    if f["status"] not in STATUSES:
        found.append(f"status must be one of: {', '.join(STATUSES)}")
    if f["branch"] != f"task/{task.name}":
        found.append(f"branch must be task/{task.name}")
    if f["pr"] and not re.fullmatch(r"[1-9]\d*", f["pr"]):
        found.append("pr must be a pull request number")
    if f["done"] and not is_date(f["done"]):
        found.append("done must be a date like 2026-12-31")
    if f["status"] == "done" and not (f["pr"] and f["done"]):
        found.append("a done task needs pr and done")
    if f["status"] != "done" and f["done"]:
        found.append("done has a date, but status is not done")
    if f["status"] == "blocked" and not f["waits"]:
        found.append("a blocked task says in waits what it waits for")
    return found


def load(folder: Path) -> tuple[list[Task], list[str]]:
    """Every task, and every problem, each starting with the file's name."""
    tasks: list[Task] = []
    found: list[str] = []
    for path in sorted(folder.glob("*.md")):
        if path.name in NOT_TASKS:
            continue
        try:
            task = parse(path.stem, path.read_text(encoding="utf-8"))
        except (BadTask, UnicodeDecodeError) as error:
            found.append(f"{path.name}: {error}")
            continue
        tasks.append(task)
        found += [f"{path.name}: {problem}" for problem in problems(task)]

    by_id: dict[str, Task] = {}
    for task in tasks:
        if task.fields["id"] in by_id:
            found.append(f"{task.name}.md: id {task.fields['id']} is used twice")
        by_id[task.fields["id"]] = task
    for task in tasks:
        for other in task.depends:
            if other not in by_id:
                found.append(f"{task.name}.md: depends on {other}, which does not exist")
            elif other >= task.fields["id"]:
                found.append(f"{task.name}.md: depends on {other}, which is not an earlier task")
            elif task.fields["status"] == "done" and by_id[other].fields["status"] != "done":
                found.append(f"{task.name}.md: is done, but {other} is not")
    if not tasks and not found:
        found.append(f"no task files in {folder}")
    return tasks, found


def check(folder: Path) -> int:
    tasks, found = load(folder)
    for problem in found:
        print(f"tasks: {problem}")
    if not found:
        print(f"tasks: {len(tasks)} task files are valid")
    return 1 if found else 0


def board(folder: Path) -> int:
    tasks, found = load(folder)
    done = [task for task in tasks if task.fields["status"] == "done"]
    for heading, group in (("Open", [t for t in tasks if t not in done]), ("Done", done)):
        print(f"{heading} ({len(group)})")
        for task in group:
            f = task.fields
            line = f"  {f['id']}  {f['status']:<9}  {f['track']}  {f['title']}"
            line += f"  (after {f['depends']})" if f["depends"] and f["status"] != "done" else ""
            line += f"  [PR {f['pr']}]" if f["pr"] else ""
            line += f"  waits: {f['waits']}" if f["waits"] else ""
            print(line)
    for problem in found:
        print(f"PROBLEM  {problem}")
    return 1 if found else 0


def main(arguments: list[str]) -> int:
    if arguments == ["check"]:
        return check(FOLDER)
    if arguments == ["board"]:
        return board(FOLDER)
    print("usage: python3 scripts/tasks.py check|board", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
