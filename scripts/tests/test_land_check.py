"""land_check.py against a pretend GitHub. Each test breaks one thing in a ready pull request."""

import base64
from collections.abc import Callable
from typing import Any

import pytest

import land_check

SHA = "a" * 40
CLEAN = "No findings. Checked the diff."
TABLE = "| # | Severity | Where | What | How | Status |\n|---|---|---|---|---|---|\n"
VERIFIED = "AC1: it opens\n$ make start\nopened\n\nAC2: it closes\n$ make stop\nclosed"


def task_text(
    status: str = "done",
    pr: str = "7",
    track: str = "full",
    review: str = CLEAN,
    verification: str = VERIFIED,
) -> str:
    done = "2026-12-31" if status == "done" else ""
    return f"""---
id: T003
title: Something
phase: 1
track: {track}
depends:
status: {status}
branch: task/T003-something
pr: {pr}
done: {done}
waits:
spend:
---
# T003: Something

## Brief

### Acceptance criteria
1. It opens.
2. It closes.

### Tests
1. Not a criterion.

## Build log
```
## Review
```

## Review
{review}

## Verification
{verification}

## Outcome
Fine.
"""


class GitHub:
    """Answers like the REST API, for the few addresses the script reads."""

    def __init__(self) -> None:
        repository = {"full_name": "me/floor"}
        self.pull: dict[str, Any] = {
            "number": 7,
            "state": "open",
            "draft": False,
            "changed_files": 1,
            "base": {"ref": "main", "repo": repository},
            "head": {"ref": "task/T003-something", "sha": SHA, "repo": repository},
        }
        self.runs: list[dict[str, Any]] = [self.run()]
        self.compare: dict[str, Any] = {"behind_by": 0}
        self.files: list[dict[str, Any]] = [
            {"filename": "apps/api/x.py", "status": "added", "patch": "+x = 1"}
        ]
        self.task = task_text()

    @staticmethod
    def run(**changes: Any) -> dict[str, Any]:
        good = {"name": "verify", "head_sha": SHA, "status": "completed", "conclusion": "success"}
        return {**good, "app": {"slug": "github-actions"}, **changes}

    def set_files(self, *files: dict[str, Any]) -> None:
        self.files = list(files)
        self.pull["changed_files"] = len(files)

    def __call__(self, path: str) -> Any:
        def page(items: list[Any]) -> list[Any]:
            number = int(path.rsplit("page=", 1)[1])
            return items[(number - 1) * 100 : number * 100]

        if path == "pulls/7":
            return self.pull
        if path.startswith("pulls/7/files?"):
            return page(self.files)
        if path.startswith(f"commits/{SHA}/check-runs?"):
            return {"check_runs": page(self.runs)}
        if path == f"compare/main...{SHA}":
            return self.compare
        if path == f"contents/tasks/T003-something.md?ref={SHA}":
            content = base64.encodebytes(self.task.encode()).decode()
            return {"encoding": "base64", "content": content}
        raise land_check.Unreadable(f"{path}: not found")


@pytest.fixture
def github() -> GitHub:
    return GitHub()


def test_ready(github: GitHub) -> None:
    report = land_check.evaluate(github, 7)
    assert (report.reasons, report.warnings, report.kind) == ([], [], "Amber")
    assert report.text().splitlines()[-1] == "READY"
    assert SHA in report.text()


def test_ready_on_the_fast_track_without_verification(github: GitHub) -> None:
    github.task = task_text(track="fast", verification="")
    report = land_check.evaluate(github, 7)
    assert (report.reasons, report.kind) == ([], "Green")


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (lambda g: g.pull.update(state="closed"), "not open"),
        (lambda g: g.pull.update(draft=True), "a draft"),
        (lambda g: g.pull["base"].update(ref="other"), "does not go to main"),
        (lambda g: g.pull["head"].update(repo={"full_name": "x/y"}), "another repository"),
        (lambda g: g.pull["head"].update(repo=None), "cannot read the state"),
        (lambda g: g.pull.update(number=8), "another pull request"),
        (lambda g: g.pull["head"].update(ref="claude/x"), "not a task branch"),
        (lambda g: g.runs.clear(), "has not run"),
        (lambda g: g.runs[0].update(name="other"), "has not run"),
        (lambda g: g.runs[0].update(app={"slug": "someone"}), "has not run"),
        (lambda g: g.runs[0].update(head_sha="b" * 40), "another commit"),
        (lambda g: g.runs[0].update(status="in_progress", conclusion=None), "not finished"),
        (lambda g: g.runs[0].update(conclusion="failure"), "not green: failure"),
        (lambda g: g.runs[0].update(conclusion="skipped"), "not green: skipped"),
        (lambda g: g.runs[0].update(conclusion="cancelled"), "not green: cancelled"),
        (lambda g: g.runs[0].update(conclusion="neutral"), "not green: neutral"),
        (lambda g: g.runs.append(g.run(conclusion="failure")), "not green: failure"),
        (lambda g: g.compare.update(behind_by=2), "2 commits behind"),
        (lambda g: g.compare.clear(), "cannot read the comparison"),
        (lambda g: g.compare.update(behind_by=None), "cannot read the comparison"),
        (lambda g: g.pull.update(changed_files=2), "not complete"),
        (lambda g: g.set_files(), "not complete"),
    ],
)
def test_not_ready_on_github(
    github: GitHub, change: Callable[[GitHub], object], reason: str
) -> None:
    change(github)
    report = land_check.evaluate(github, 7)
    assert len(report.reasons) == 1 and reason in report.reasons[0], report.reasons
    assert "NOT READY" in report.text()


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"status": "review"}, "status is review"),
        ({"pr": "6"}, "pr is 6, not 7"),
        ({"pr": ""}, "pr is empty"),
        ({"review": ""}, "no review"),
        ({"review": TABLE}, "table is empty"),
        ({"review": f"{CLEAN}\n{TABLE}| 1 | major | a | b | c | fixed |"}, "says both"),
        ({"review": f"{TABLE}| 1 | Blocker | a | b | c | open |"}, "1 (blocker) is not fixed"),
        ({"review": f"{TABLE}| 2 | major | a | b | c | |"}, "2 (major) is not fixed"),
        ({"review": f"{TABLE}| 2 | major | a | b | c | not fixed |"}, "is not fixed"),
        ({"review": f"{TABLE}| 2 | major | a | b | c | fixed partly |"}, "is not fixed"),
        ({"review": f"{TABLE}| 2 | major | a | b | c | fixed? no |"}, "is not fixed"),
        ({"review": f"{TABLE}2 | major | a | b | c | open"}, "cannot read this line"),
        ({"review": f"{TABLE}- **Blocker**: broken"}, "cannot read this line"),
        ({"review": "| 1 | blocker | a | b | c | open |\n" * 3}, "starts neither"),
        ({"review": "Looks good."}, "starts neither"),
        ({"review": f"{CLEAN}\n\n## Second review\nBlocker"}, "unknown part"),
        ({"review": f"{CLEAN}\n\n# Second review\nIt breaks"}, "unknown part"),
        ({"review": f"{CLEAN}\n\n  ## Second review\nIt breaks"}, "unknown part"),
        ({"review": f"{CLEAN}\n\nBlocker, open: the list is lost"}, "also names a blocker"),
        ({"review": f"{TABLE}| 3 | serious | a | b | c | fixed |"}, "cannot read this line"),
        ({"review": f"{TABLE}| 3 | major | a | b | fixed |"}, "cannot read this line"),
        ({"verification": VERIFIED.split("AC2")[0]}, "criterion 2 has no verification"),
        ({"verification": VERIFIED + "\nAC2: again\nyes"}, "2 has two"),
        ({"verification": VERIFIED + "\nAC3: more\nyes"}, "does not exist: 3"),
        ({"verification": "AC1: it opens\nAC2: it closes\nyes"}, "1 shows no evidence"),
        ({"verification": VERIFIED + "\nThis is Unverified."}, "says `unverified`"),
        ({"verification": VERIFIED + "\nnot met, too slow"}, "says `not met`"),
        ({"track": "fast", "verification": "AC1: unverified"}, "says `unverified`"),
    ],
)
def test_not_ready_in_the_task_file(github: GitHub, changes: dict[str, str], reason: str) -> None:
    github.task = task_text(**changes)
    report = land_check.evaluate(github, 7)
    assert [found for found in report.reasons if reason in found], report.reasons


def test_fixed_findings_and_open_minors_are_ready(github: GitHub) -> None:
    rows = "| 1 | Major | a | `x \\| y` | c | Fixed in 1a2b3c4 |\n| 2 | minor | a | b | c | |"
    github.task = task_text(review=TABLE + rows)
    assert land_check.evaluate(github, 7).ready


def test_criteria_that_are_not_a_list(github: GitHub) -> None:
    github.task = task_text().replace("1. It opens.\n2. It closes.", "It opens.")
    assert not land_check.evaluate(github, 7).ready


def test_no_answer_at_all_is_not_ready() -> None:
    def broken(path: str) -> Any:
        raise land_check.Unreadable("no answer")

    assert not land_check.evaluate(broken, 7).ready
    assert not land_check.evaluate(lambda path: None, 7).ready
    assert not land_check.evaluate(lambda path: {}, 7).ready


def test_more_files_than_one_page(github: GitHub) -> None:
    many = [{"filename": f"a/{n}.py", "status": "added", "patch": ""} for n in range(250)]
    github.set_files(*many, {"filename": "Makefile", "status": "modified", "patch": ""})
    assert land_check.evaluate(github, 7).kind == "Guarded (Makefile)"


@pytest.mark.parametrize(
    "path",
    [
        ".github/workflows/ci.yml",
        "scripts/tasks.py",
        ".claude/agents/reviewer.md",
        "docs/process/workflow.md",
        "CLAUDE.md",
        "ruff.toml",
        "apps/web/tsconfig.json",
        "tsconfig.base.json",
        "sitecustomize.py",
        "compose.yaml",
        "docker-compose.override.yml",
        "apps/web/Dockerfile",
        ".dockerignore",
        "apps/web/playwright.config.ts",
        "eslint.config.mjs",
        "apps/web/vitest.config.ts",
        "apps/web/test/no-network.ts",
        ".gitleaksignore",
        "GNUmakefile",
        "scripts/.ignore",
        "config/.gitattributes",
        "package.json",
        "pyproject.toml",
        "pnpm-workspace.yaml",
        "apps/api/floor/agents/analyst.py",
        "apps/api/floor/daily/work.py",
        "apps/api/floor/calculations/figures.py",
        "apps/api/floor/companies/price_page.py",
        "apps/api/floor/llm/ledger.py",
        "apps/api/floor/sources/sec_answers.py",
        "apps/api/evals/baseline.json",
        "apps/api/evals/checks.yaml",
        "apps/api/floor/app.py",
        "apps/api/floor/core/requests.py",
        "apps/api/floor/core/settings.py",
        "apps/api/floor/evals.py",
        "apps/api/tests/test_evals.py",
        "apps/api/tests/test_llm.py",
        "apps/api/tests/ways_to_a_model.py",
        "apps/web/lib/hosts.ts",
        "apps/web/next.config.ts",
        "apps/web/proxy.ts",
    ],
)
def test_guarded(github: GitHub, path: str) -> None:
    github.set_files({"filename": path, "status": "modified", "patch": ""})
    report = land_check.evaluate(github, 7)
    assert report.kind == f"Guarded ({path})"
    assert "Only someone who did not build it" in report.text()


def test_what_an_app_needs_is_not_guarded(github: GitHub) -> None:
    paths = ["apps/web/package.json", "apps/api/pyproject.toml", "pnpm-lock.yaml", "uv.lock"]
    paths += ["apps/api/floor/core/logs.py", "apps/api/tests/test_x.py", "apps/web/app/page.tsx"]
    github.set_files(*[{"filename": path, "status": "modified"} for path in paths])
    assert land_check.evaluate(github, 7).kind == "Amber"


def test_moving_a_guarded_file_away_is_guarded(github: GitHub) -> None:
    github.set_files(
        {"filename": "old.yml", "previous_filename": ".github/a.yml", "status": "renamed"}
    )
    assert land_check.evaluate(github, 7).kind.startswith("Guarded")


MIGRATION = "apps/api/migrations/versions/002_x.py"
SAFE = "+def upgrade():\n+    op.create_table('a')\n+\n+def downgrade():\n+    op.drop_table('a')"
DROPS = "+def upgrade():\n+    op.drop_column('a', 'b')"


@pytest.mark.parametrize(
    ("file", "warning"),
    [
        ({"filename": MIGRATION, "status": "added", "patch": SAFE}, None),
        ({"filename": MIGRATION, "status": "added", "patch": DROPS}, "drops or deletes"),
        ({"filename": MIGRATION, "status": "added", "patch": "+DELETE FROM a"}, "drops or"),
        ({"filename": MIGRATION, "status": "modified", "patch": "+x"}, "already there"),
        ({"filename": MIGRATION, "status": "removed", "patch": "-x"}, "already there"),
        ({"filename": MIGRATION, "status": "added"}, "does not show"),
        ({"filename": "docs/product/product_plan.md", "status": "modified"}, "product plan"),
    ],
)
def test_possible_red(github: GitHub, file: dict[str, Any], warning: str | None) -> None:
    github.set_files(file)
    report = land_check.evaluate(github, 7)
    if warning is None:
        assert report.warnings == []
    else:
        assert len(report.warnings) == 1 and warning in report.warnings[0]
        assert "POSSIBLE RED" in report.text()
