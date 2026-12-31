"""What the scout gets to see, and the form in which it must answer."""

from __future__ import annotations

import re

from pydantic import BaseModel

from floor.agents.shapes import Line, Names


class Noted(BaseModel):
    """One thing that code noted about a company. `text` is a sentence of ours, in which a title
    can come from outside. `begins` is the start of an announcement, and all from outside."""

    id: str
    text: str
    new: bool  # since the last look
    large: bool = False  # reason enough to look in the middle of a week
    begins: str = ""
    url: str | None = None


class Offered(BaseModel):
    """A company that the scout may choose."""

    ticker: str
    name: str
    facts: list[Noted]


class Choice(BaseModel):
    """The facts come first, and then what they lead to."""

    facts: Names
    why: Line
    company: Line  # its ticker


class Choices(BaseModel):
    """The scout's answer, the best one first. Empty: nothing is worth it."""

    choices: list[Choice]

    @classmethod
    def invented(cls, prompt: str) -> str:
        """For the made-up model: the first company with something new, for a made-up reason."""
        for ticker, inside in re.findall(
            r'<company id="([^"]+)".*?>\n(.*?)\n</company>', prompt, re.S
        ):
            if new := re.search(r'<fact id="(\w+)" new="yes">', inside):
                choice = Choice(
                    facts=[new[1]],
                    why="Something new happened here that could change what the share is worth.",
                    company=ticker,
                )
                return cls(choices=[choice]).model_dump_json()
        return cls(choices=[]).model_dump_json()


class Picked(BaseModel):
    """A choice after the check by code. `why` is empty when its words did not stand."""

    ticker: str
    named: list[str]
    why: str
