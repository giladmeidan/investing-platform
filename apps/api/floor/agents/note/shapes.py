"""The form in which the editor must answer."""

from __future__ import annotations

import re

from pydantic import BaseModel

from floor.agents.shapes import Line, Names


class Said(BaseModel):
    company: Line  # the ticker of the one company it is about
    text: Line  # {F1} stands for a figure of ours
    passages: Names


class SaidAgain(BaseModel):
    id: Line  # of the sentence that did not stand
    text: Line  # empty: nothing can be said
    passages: Names


class Corrected(BaseModel):
    sentences: list[SaidAgain]

    @classmethod
    def invented(cls, prompt: str) -> str:
        """For the made-up model: it gives up each sentence."""
        names = re.findall(r'<sentence id="(S\d+)"', prompt)
        said = [SaidAgain(id=name, text="", passages=[]) for name in names]
        return cls(sentences=said).model_dump_json()


class Edited(BaseModel):
    sentences: list[Said]

    @classmethod
    def invented(cls, prompt: str) -> str:
        """For the made-up model: the first words of a passage, a figure, and planted mistakes."""
        found = re.findall(
            r'<passage id="(P\d+)" company="(\S+?)" [^>]*kind="text">\n(.*?)\n</passage>',
            prompt,
            re.DOTALL,
        )
        said = [
            Said(company=company, text=text.split(". ")[0].rstrip(".")[:200] + ".", passages=[name])
            for name, company, text in found[:2]
        ]
        if sales := re.search(r"^(F\d+): (\S+), sales,", prompt, re.MULTILINE):
            words = f"The company's sales were {{{sales[1]}}}."
            said.append(Said(company=sales[2], text=words, passages=[]))
        if found:
            # Code refuses the first two of these, and only the made-up checker the third.
            name, company, _ = found[0]
            said += [
                Said(company=company, text=text, passages=[name])
                for text in (
                    "It has 987,654 invented shops.",
                    "The market fell because of it.",
                    "Everybody likes the company.",
                )
            ]
        return cls(sentences=said).model_dump_json()
