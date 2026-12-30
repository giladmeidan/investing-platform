"""Reads the company list, and says exactly what is wrong with it."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal, Self

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)

from floor.core.settings import DEFAULT_COMPANIES_FILE, EXAMPLE_COMPANIES_FILE

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Ticker = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, to_upper=True)]


class ListError(Exception):
    """The list cannot be used. The message is for the owner."""


class ListedCompany(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Text
    ticker: Ticker
    market: Literal["US", "IL"]
    sec_id: Annotated[int, Field(gt=0, lt=10**10)] | None = None
    reports: Literal["domestic", "foreign", "none"]

    @model_validator(mode="after")
    def sec_id_fits_reports(self) -> Self:
        if self.reports == "none" and self.sec_id is not None:
            raise ValueError("reports is none, so there must be no sec_id")
        if self.reports != "none" and self.sec_id is None:
            raise ValueError(f"sec_id is missing (needed when reports is {self.reports})")
        return self


def choose_file(setting: str) -> tuple[Path, str]:
    """The file to read, and a sentence that says which one and why."""
    path = Path(setting)
    if path.is_file():
        return path, f"Company list: {setting}"
    if setting == DEFAULT_COMPANIES_FILE:
        return (
            Path(EXAMPLE_COMPANIES_FILE),
            f"Company list: the example, because there is no {setting}",
        )
    raise ListError(f"COMPANIES_FILE is {setting}, but there is no such file in config/.")


def problems_of(error: ValidationError) -> list[str]:
    found = []
    for one in error.errors():
        field = ".".join(map(str, one["loc"]))
        if one["type"] == "missing":
            found.append(f"{field} is missing")
        elif one["type"] == "extra_forbidden":
            found.append(f"{field} is not a known setting")
        elif one["type"] == "literal_error":
            found.append(f"{field} is {one['input']!r}, it must be {one['ctx']['expected']}")
        elif one["type"] == "string_too_short":
            found.append(f"{field} is empty")
        elif not field:
            found.append(str(one["ctx"]["error"]))
        else:
            found.append(f"{field} is {one['input']!r}, which is not valid")
    return found


def repeated_keys(node: yaml.Node | None) -> list[str]:
    """YAML quietly keeps the last of two equal names, so a company could vanish unseen."""
    found = []
    if isinstance(node, yaml.MappingNode):
        seen: dict[str, int] = {}
        for key, value in node.value:
            line = key.start_mark.line + 1
            if key.value in seen:
                found.append(f"line {line}: {key.value} is already on line {seen[key.value]}")
            seen.setdefault(key.value, line)
            found += repeated_keys(value)
    elif isinstance(node, yaml.SequenceNode):
        for item in node.value:
            found += repeated_keys(item)
    return found


def with_mistakes(path: Path, mistakes: list[str]) -> ListError:
    return ListError("\n".join([f"{path} has mistakes:", *(f"  - {m}" for m in mistakes)]))


def read_list(path: Path) -> list[ListedCompany]:
    """Every company in the file. Raises ListError with every mistake in it."""
    try:
        # BaseLoader reads every value as text: a ticker like ON or NO is not a yes or no.
        text = path.read_text(encoding="utf-8")
        tree = yaml.compose(text, Loader=yaml.BaseLoader)
        content = yaml.load(text, Loader=yaml.BaseLoader)
    except yaml.MarkedYAMLError as error:
        line = f", line {error.problem_mark.line + 1}" if error.problem_mark else ""
        raise ListError(f"{path}{line}: this is not valid YAML ({error.problem})") from None
    except (yaml.YAMLError, OSError, UnicodeDecodeError) as error:
        raise ListError(f"{path} cannot be read: {error}") from None

    if repeated := repeated_keys(tree):
        hint = "each company starts with a dash, and each name is there once"
        raise with_mistakes(path, [f"{one} ({hint})" for one in repeated])
    if not isinstance(content, dict) or list(content) != ["companies"]:
        raise ListError(f"{path} must have one part, named companies")
    entries = content["companies"]
    if not isinstance(entries, list) or not entries:
        raise ListError(f"{path}: companies must be a list with at least one company")
    assert isinstance(tree, yaml.MappingNode)
    lines = [node.start_mark.line + 1 for node in tree.value[0][1].value]

    companies: list[ListedCompany] = []
    mistakes: list[str] = []
    seen: dict[str | int, int] = {}
    for entry, line in zip(entries, lines, strict=True):
        if not isinstance(entry, dict):
            mistakes.append(f"line {line}: not a company, it needs name, ticker, market, reports")
            continue
        label = f"line {line} ({entry.get('name') or entry.get('ticker') or 'no name'})"
        try:
            company = ListedCompany.model_validate(entry)
        except ValidationError as error:
            mistakes += [f"{label}: {problem}" for problem in problems_of(error)]
            continue
        for what, value in (("ticker", company.ticker), ("sec_id", company.sec_id)):
            if value is None:
                continue
            if value in seen:
                mistakes.append(
                    f"{label}: the same company is on line {seen[value]} ({what} {value})"
                )
                break
            seen[value] = line
        companies.append(company)
    if mistakes:
        raise with_mistakes(path, mistakes)
    return companies
