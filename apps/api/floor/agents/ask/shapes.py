"""The forms in which the models must answer about a question of the owner."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel

from floor.agents.shapes import Line, Names

# What the floor holds but no agent may read, or does not hold at all.
Beyond = Literal["news", "prices", "forecasts", "ideas", "other"]
Side = Literal["none", "for", "against"]
Extent = Literal["all", "part", "nothing"]


class Understood(BaseModel):
    """What to look for. Code does the looking."""

    companies: list[Line]  # tickers of the owner's list
    outside: list[Line]  # companies in the question that are not on it
    searches: list[Line]
    figures: bool
    latest: bool
    advice: bool
    beyond: list[Beyond]

    @classmethod
    def invented(cls, prompt: str) -> str:
        """For the made-up model: names and long words of the question, as they stand."""
        [question] = re.findall(r"<question>\n(.*?)\n</question>", prompt, re.DOTALL)
        listed = re.findall(r"^(\S+): (.+?)(?: \(.*\))?$", prompt, re.MULTILINE)
        words = re.findall(r"[A-Za-z]{4,}", question)
        names = {one.lower() for _, name in listed for one in name.split()}
        return cls(
            companies=[ticker for ticker, name in listed if name.lower() in question.lower()],
            outside=["Tesla"] if "Tesla" in question else [],
            searches=[one for one in words if one.lower() not in names][:8],
            figures="sales" in question.lower(),
            latest="announce" in question.lower(),
            advice="buy" in question.lower(),
            beyond=["prices"] if "price" in question.lower() else [],
        ).model_dump_json()


class Said(BaseModel):
    company: Line  # the ticker of the one company it is about
    side: Side
    text: Line  # {F1} stands for a figure of ours
    passages: Names


class Answered(BaseModel):
    extent: Extent  # how much of the question the material answers
    sentences: list[Said]
    not_found: list[Line]  # what the question asks and the material does not hold

    @classmethod
    def invented(cls, prompt: str) -> str:
        """For the made-up model: the first words of the passages, a figure, planted mistakes."""
        found = re.findall(
            r'<passage id="(P\d+)" company="(\S+?)" [^>]*kind="text">\n(.*?)\n</passage>',
            prompt,
            re.DOTALL,
        )
        sides: tuple[Side, Side] = ("for", "against") if "Both sides" in prompt else ("none",) * 2
        said = [
            Said(
                company=company,
                side=sides[at % 2],
                text=text.split(". ")[0].rstrip(".")[:200] + ".",
                passages=[name],
            )
            for at, (name, company, text) in enumerate(found[:3])
        ]
        if sales := re.search(r"^(F\d+): (\S+), sales,", prompt, re.MULTILINE):
            words = f"Sales were {{{sales[1]}}}."
            said.append(Said(company=sales[2], side=sides[0], text=words, passages=[]))
        if found:
            # Code refuses the first of these, and only the made-up checker the second.
            name, company, _ = found[0]
            said += [
                Said(company=company, side=sides[0], text=text, passages=[name])
                for text in ("It has 987,654 invented shops.", "Everybody likes the company.")
            ]
        extent: Extent = "all" if said else "nothing"
        return cls(extent=extent, sentences=said, not_found=[]).model_dump_json()
