"""The job that protects main must never pass without having run the gate."""

import re
from typing import Any

import yaml

import tasks

ROOT = tasks.FOLDER.parent
TEXT = (ROOT / ".github/workflows/ci.yml").read_text()
CI: dict[Any, Any] = yaml.safe_load(TEXT)
JOB = CI["jobs"]["verify"]


def test_verify_is_the_only_job_and_cannot_be_skipped_or_forgiven() -> None:
    assert list(CI["jobs"]) == ["verify"]
    assert JOB["name"] == "verify"
    for part in [JOB, *JOB["steps"]]:
        assert "if" not in part
        assert "continue-on-error" not in part
    # YAML reads the key `on` as True. No path filter: a filtered run never reports.
    assert CI[True] == {"pull_request": {"branches": ["main"]}}


def test_it_runs_the_same_command_as_a_laptop() -> None:
    commands = [step["run"] for step in JOB["steps"] if "run" in step]
    assert commands[-2:] == ["make -f Makefile setup", "make -f Makefile verify"]


def test_it_can_only_read_and_uses_no_secret() -> None:
    assert CI["permissions"] == {"contents": "read"}
    assert "permissions" not in JOB
    assert "secrets." not in TEXT


def test_every_action_is_pinned_to_a_commit() -> None:
    used = [step["uses"] for step in JOB["steps"] if "uses" in step]
    assert used
    assert all(re.fullmatch(r"[\w-]+/[\w-]+@[0-9a-f]{40}", action) for action in used)


def test_the_gate_runs_every_check() -> None:
    script = (ROOT / "scripts/verify.sh").read_text()
    loop = re.search(r"for check in (.+); do", script)
    assert loop and loop[1].split() == [
        *("format-check", "lint", "types", "api-types-check", "test", "tasks", "private"),
        *("secrets", "test-database", "build", "journey"),
    ]
