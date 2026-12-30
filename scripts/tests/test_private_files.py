import pytest

from private_files import private_files


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        "apps/api/.env",
        ".env.production",
        "config/companies.local.yaml",
        ".claude/settings.local.json",
        "Companies.LOCAL.csv",
        "config/companies.local.yml",
        "config/mine.yaml",
    ],
)
def test_private(path: str) -> None:
    assert private_files(["README.md", path]) == [path]


def test_not_private() -> None:
    paths = [".env.example", "config/companies.example.yaml", "docs/local.md", "envs/a.py"]
    assert private_files(paths) == []
