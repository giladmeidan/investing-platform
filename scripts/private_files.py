"""Fails when git tracks a file that must stay on the owner's computer."""

from __future__ import annotations

import subprocess
import sys


def private_files(paths: list[str]) -> list[str]:
    found = []
    for path in paths:
        name = path.rsplit("/", 1)[-1].lower()
        is_env = name == ".env" or (name.startswith(".env.") and name != ".env.example")
        is_list = path.startswith("config/") and path != "config/companies.example.yaml"
        if is_env or is_list or ".local." in name:
            found.append(path)
    return found


def main() -> int:
    listing = subprocess.run(["git", "ls-files", "-z"], check=True, capture_output=True, text=True)
    paths = [path for path in listing.stdout.split("\0") if path]
    if not paths:
        print("private: git lists no files, so nothing was checked")
        return 1
    found = private_files(paths)
    for path in found:
        print(f"private: {path} is tracked by git and must not be. Run: git rm --cached {path}")
    if not found:
        print(f"private: none of the {len(paths)} tracked files is private")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
