"""May this pull request be merged? `python3 scripts/land_check.py <number>`

Says READY, or NOT READY with everything that is missing. It only reads, and never merges.
What it cannot read counts as missing. Standard library only, and Python 3.9.
"""

from __future__ import annotations

import base64
import json
import re
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.parse import quote

import tasks

# Takes a path below repos/{owner}/{repo}/ and returns GitHub's answer.
Api = Callable[[str], Any]

# The checks and rules (docs/process/standing-answers.md). A folder ends with "/".
GUARDED_FOLDERS = (
    ".github/",
    "scripts/",
    ".claude/",
    "docs/process/",
    # Code that chooses a figure, reads a source or runs an agent (docs/plan/retro-phase-1.md).
    "apps/api/evals/",
    "apps/api/floor/agents/",
    "apps/api/floor/calculations/",
    "apps/api/floor/companies/",
    "apps/api/floor/daily/",
    "apps/api/floor/llm/",
    "apps/api/floor/record/",
    "apps/api/floor/sources/",
)
# Among them are files that would quietly replace a check or hide files from one.
GUARDED_NAMES = {
    "Makefile",
    "makefile",
    "GNUmakefile",
    ".ignore",
    ".ruffignore",
    ".gitattributes",
    ".npmrc",
    ".nvmrc",
    ".pnpmfile.cjs",
    ".pnpmfile.mjs",
    ".python-version",
    "pnpm-workspace.yaml",
    "uv.toml",
    "CLAUDE.md",
    "conftest.py",
    "sitecustomize.py",
    "usercustomize.py",
    "Dockerfile",
    ".dockerignore",
    "ruff.toml",
    ".ruff.toml",
    "mypy.ini",
    "pytest.ini",
    ".pre-commit-config.yaml",
    ".prettierignore",
    ".gitignore",
    ".gitleaks.toml",
    ".gitleaksignore",
    "no-network.ts",
}
GUARDED_PATTERN = re.compile(
    r"(eslint|prettier|vitest|playwright)\.config\.\w+|tsconfig.*\.json|(docker-)?compose.*\.ya?ml"
)

# At the top they choose the tools of the gate. Those of an app only hold what the app needs.
GUARDED_PATHS = {
    "package.json",
    "pyproject.toml",
    # They hold a limit, a mark or a protection (the security pass of phase 2).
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
}

PRODUCT_PLAN = "docs/product/product_plan.md"
MIGRATION = re.compile(r"(^|/)(migrations|alembic/versions)/.+\.(py|sql)$")
DELETES = re.compile(r"\bdrop\b|\bdrop_|\bdelete\b|\btruncate\b", re.IGNORECASE)


SEVERITIES = ("blocker", "major", "minor")
FIXED = re.compile(r"fixed( in)?( `?[0-9a-f]{7,40}`?)?")


class Unreadable(Exception):
    """An answer that is not what we expect. Always a reason not to merge."""


@dataclass
class Report:
    number: int
    sha: str = ""
    kind: str = "unknown"
    reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return not self.reasons

    def text(self) -> str:
        lines = [f"Pull request {self.number}, commit {self.sha or 'unknown'}, kind: {self.kind}"]
        if self.kind.startswith("Guarded"):
            lines.append("Only someone who did not build it may merge it, after reading all of it.")
        lines += [
            f"POSSIBLE RED: {warning}. If so, the owner decides." for warning in self.warnings
        ]
        lines.append("READY" if self.ready else "NOT READY")
        lines += [f"- {reason}" for reason in self.reasons]
        return "\n".join(lines)


# --- Reading a task file


def section(text: str, heading: str) -> str | None:
    """The text below a heading, up to the next one of the same or a higher level.

    Lines inside a ``` block are never headings. None when the heading is missing or doubled.
    """
    level = len(heading) - len(heading.lstrip("#"))
    kept: list[str] = []
    seen = 0
    inside = in_fence = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        mark = None if in_fence else re.match(r"(#+) ", line)
        if mark and len(mark[1]) <= level:
            inside = line.rstrip() == heading
            seen += inside
        elif inside:
            kept.append(line)
    return "\n".join(kept).strip() if seen == 1 else None


def heading_reasons(body: str) -> list[str]:
    """A second review under another heading must not go unseen."""
    known = ["Brief", "Build log", "Review", "Verification", "Outcome"]
    found = []
    in_fence = False
    for line in body.splitlines():
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        elif not in_fence and (mark := re.match(r" {0,3}(#{1,2})\s+(.*)", line)):
            # The one title of the file is fine; any other must be a part we know.
            found.append(mark[2].strip() if line.startswith("## ") else line.strip())
    if found and re.match(r"# T\d{3}: ", found[0]):
        del found[0]
    return [f"unknown part in the task file: {name}" for name in found if name not in known]


def review_reasons(body: str) -> list[str]:
    """Either `No findings.` first and no table, or the template's table and nothing else."""
    lines = [line.strip() for line in (section(body, "## Review") or "").splitlines()]
    lines = [line for line in lines if line]
    if not lines:
        return ["the task file has no review"]
    if lines[0].startswith("No findings."):
        if any("|" in line for line in lines):
            return ["the review says both `No findings.` and has a table"]
        if named := [word for word in SEVERITIES if re.search(rf"\b{word}", " ".join(lines), re.I)]:
            return [f"the review says `No findings.` and also names a {named[0]}; use the table"]
        return []
    if not (
        re.fullmatch(r"\| *# *\| *Severity *\|.*\| *Status *\|", lines[0])
        and len(lines) > 1
        and re.fullmatch(r"\|( *:?-+:? *\|){6}", lines[1])
    ):
        return ["the review starts neither with `No findings.` nor with the template's table"]
    if len(lines) == 2:
        return ["the review's table is empty and there is no line `No findings.`"]
    reasons = []
    for line in lines[2:]:
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line)]
        if len(cells) != 8 or cells[0] or cells[7] or cells[2].lower() not in SEVERITIES:
            reasons.append(f"cannot read this line of the review: {line[:80]}")
        elif cells[2].lower() != "minor" and not FIXED.fullmatch(cells[6].lower()):
            reasons.append(f"review finding {cells[1]} ({cells[2].lower()}) is not fixed")
    return reasons


def verification_reasons(body: str, track: str) -> list[str]:
    text = section(body, "## Verification") or ""
    reasons = [
        f"the verification says `{word}`"
        for word in ("unverified", "not met")
        if re.search(rf"\b{word}\b", text, re.IGNORECASE)
    ]
    if track != "full":
        return reasons
    listed = section(body, "### Acceptance criteria") or ""
    criteria = re.findall(r"^(\d+)\. ", listed, re.MULTILINE)
    if not criteria or len(set(criteria)) != len(criteria):
        return [*reasons, "cannot read the acceptance criteria as a numbered list"]
    entries: dict[str, list[str]] = {}
    current: list[str] = []
    for line in text.splitlines():
        start = re.match(r"AC(\d+):", line)
        if start and start[1] in entries:
            reasons.append(f"criterion {start[1]} has two verification entries")
        if start:
            current = entries.setdefault(start[1], [])
        elif line.strip() and not line.startswith("```"):
            current.append(line)
    for number in criteria:
        if number not in entries:
            reasons.append(f"criterion {number} has no verification entry")
        elif not entries[number]:
            reasons.append(f"the verification entry of criterion {number} shows no evidence")
    extra = [number for number in entries if number not in criteria]
    if extra:
        reasons.append(f"verification of a criterion that does not exist: {', '.join(extra)}")
    return reasons


# --- Reading GitHub


def pages(api: Api, path: str, key: str | None = None) -> Iterator[Any]:
    for page in range(1, 100):
        answer = api(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
        items = answer[key] if key else answer
        if not isinstance(items, list):
            raise Unreadable(f"{path}: not a list")
        yield from items
        if len(items) < 100:
            return
    raise Unreadable(f"{path}: too many pages")


def pull_reasons(pull: Any, number: int) -> list[str]:
    reasons = []
    if pull["number"] != number:
        raise Unreadable("GitHub answered with another pull request")
    if pull["state"] != "open":
        reasons.append("the pull request is not open")
    if pull["draft"] is not False:
        reasons.append("the pull request is a draft")
    if pull["base"]["ref"] != "main":
        reasons.append("the pull request does not go to main")
    if pull["head"]["repo"]["full_name"] != pull["base"]["repo"]["full_name"]:
        reasons.append("the pull request comes from another repository")
    return reasons


def verify_reasons(api: Api, sha: str) -> list[str]:
    runs = [
        run
        for run in pages(api, f"commits/{sha}/check-runs?filter=latest", "check_runs")
        if run["name"] == "verify" and run["app"]["slug"] == "github-actions"
    ]
    if not runs:
        return ["`verify` has not run on the latest commit"]
    reasons = []
    for run in runs:
        if run["head_sha"] != sha:
            raise Unreadable("a check of another commit")
        if run["status"] != "completed":
            reasons.append(f"`verify` is not finished: {run['status']}")
        elif run["conclusion"] != "success":  # skipped, cancelled and neutral are not a pass
            reasons.append(f"`verify` is not green: {run['conclusion']}")
    return reasons


def behind_reasons(api: Api, sha: str) -> list[str]:
    behind = api(f"compare/main...{sha}")["behind_by"]
    if type(behind) is not int:
        raise Unreadable("behind_by is not a number")
    return [f"the branch is {behind} commits behind main"] if behind else []


def read_task(api: Api, branch: str, sha: str) -> tasks.Task:
    if not re.fullmatch(r"task/T\d{3}-[a-z0-9-]+", branch):
        raise Unreadable(f"{branch} is not a task branch, so there is no task file to check")
    name = branch[len("task/") :]
    answer = api(f"contents/tasks/{name}.md?ref={sha}")
    if answer["encoding"] != "base64":
        raise Unreadable(f"tasks/{name}.md: unknown encoding")
    return tasks.parse(name, base64.b64decode(answer["content"]).decode())


def task_reasons(task: tasks.Task, number: int) -> list[str]:
    reasons = [f"the task file is not valid: {problem}" for problem in tasks.problems(task)]
    if task.fields["status"] != "done":
        reasons.append(f"the task's status is {task.fields['status']}, not done")
    if task.fields["pr"] != str(number):
        reasons.append(f"the task's pr is {task.fields['pr'] or 'empty'}, not {number}")
    reasons += heading_reasons(task.body) + review_reasons(task.body)
    return reasons + verification_reasons(task.body, task.fields["track"])


# --- The kind, and what may need the owner


def is_guarded(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return (
        path.startswith(GUARDED_FOLDERS)
        or path in GUARDED_PATHS
        or name in GUARDED_NAMES
        or GUARDED_PATTERN.fullmatch(name) is not None
    )


def paths_of(file: Any) -> list[str]:
    """A renamed file counts at its old place too."""
    return [file["filename"], *([file["previous_filename"]] if "previous_filename" in file else [])]


def kind_of(files: list[Any], track: str | None) -> str:
    guarded = [path for file in files for path in paths_of(file) if is_guarded(path)]
    if guarded:
        more = f" and {len(guarded) - 1} more" if len(guarded) > 1 else ""
        return f"Guarded ({guarded[0]}{more})"
    return {"fast": "Green", "full": "Amber"}.get(track or "", "unknown")


def forward_part(patch: str) -> str:
    """The added lines of a migration, without its `downgrade`, which always drops."""
    added = [line[1:] for line in patch.splitlines() if line.startswith("+")]
    kept, skipping = [], False
    for line in added:
        if line and not line[0].isspace():
            skipping = line.startswith("def downgrade")
        if not skipping:
            kept.append(line)
    return "\n".join(kept)


def warnings_of(files: list[Any]) -> list[str]:
    found = []
    for file in files:
        paths = paths_of(file)
        if PRODUCT_PLAN in paths:
            found.append("the product plan changes")
        if not any(MIGRATION.search(path) for path in paths):
            continue
        if file["status"] != "added":
            found.append(f"{file['filename']}: a migration that was already there changes")
        elif "patch" not in file:
            found.append(f"{file['filename']}: GitHub does not show this migration, read it")
        elif DELETES.search(forward_part(file["patch"])):
            found.append(f"{file['filename']}: the migration drops or deletes something")
    return found


def evaluate(api: Api, number: int) -> Report:
    report = Report(number)

    def attempt(what: str, step: Callable[[], Any]) -> Any:
        """Runs one check. Anything it cannot read becomes a reason."""
        try:
            return step()
        except (Unreadable, LookupError, TypeError, ValueError, AttributeError) as error:
            report.reasons.append(f"cannot read {what}: {type(error).__name__}: {error}")
            return None

    pull = attempt("the pull request", lambda: api(f"pulls/{number}"))
    head = attempt("its commit", lambda: (str(pull["head"]["sha"]), str(pull["head"]["ref"])))
    if head is None:
        return report
    report.sha, branch = head
    sha = report.sha

    def read_files() -> list[Any]:
        files = list(pages(api, f"pulls/{number}/files"))
        if not files or len(files) != pull["changed_files"]:
            raise Unreadable("the list of changed files is not complete")
        return files

    for what, step in (
        ("the state of the pull request", lambda: pull_reasons(pull, number)),
        ("the checks", lambda: verify_reasons(api, sha)),
        ("the comparison with main", lambda: behind_reasons(api, sha)),
    ):
        report.reasons += attempt(what, step) or []
    task = attempt("the task file", lambda: read_task(api, branch, sha))
    if task is not None:
        report.reasons += attempt("the task file", lambda: task_reasons(task, number)) or []
    files = attempt("the changed files", read_files)
    if files is not None:
        track = task.fields["track"] if task is not None else None
        report.kind = attempt("the kind", lambda: kind_of(files, track)) or "unknown"
        report.warnings = attempt("the changed files", lambda: warnings_of(files)) or []
    return report


def github_api() -> Api:
    remote = subprocess.run(
        ["git", "remote", "get-url", "origin"], check=True, capture_output=True, text=True
    ).stdout.strip()
    match = re.search(r"([\w.-]+)/([\w.-]+?)(\.git)?/?$", remote)
    if not match:
        raise SystemExit(f"land_check: cannot read the repository from {remote!r}")
    repository = f"{quote(match[1])}/{quote(match[2])}"

    def api(path: str) -> Any:
        done = subprocess.run(
            ["gh", "api", f"repos/{repository}/{path}"], capture_output=True, text=True
        )
        if done.returncode != 0:
            raise Unreadable(f"{path}: {done.stderr.strip()[:200]}")
        return json.loads(done.stdout)

    return api


def main(arguments: list[str]) -> int:
    if len(arguments) != 1 or not re.fullmatch(r"[1-9]\d*", arguments[0]):
        print("usage: python3 scripts/land_check.py <pull request number>", file=sys.stderr)
        return 2
    report = evaluate(github_api(), int(arguments[0]))
    print(report.text())
    return 0 if report.ready else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
