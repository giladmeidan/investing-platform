"""What goes between the steps of a run, and the forms in which a model must answer."""

from __future__ import annotations

import re
from typing import Annotated, Literal, get_args

from pydantic import AfterValidator, BaseModel

Section = Literal["business", "earning", "changes", "risks"]
SECTIONS: tuple[Section, ...] = get_args(Section)


# One line, with plain spaces only.
Line = Annotated[str, AfterValidator(lambda text: " ".join(text.split()))]


# A writer sometimes puts two names in one string: "A12 A14".
Names = Annotated[
    list[str], AfterValidator(lambda names: [one for name in names for one in split(name)])
]


def split(names: str) -> list[str]:
    return re.findall(r"[^\s,;]+", names)


class Fact(BaseModel):
    about: Section
    text: Line
    passages: Names  # such as "A12": passage 12 of the annual report


class Facts(BaseModel):
    facts: list[Fact]

    @classmethod
    def invented(cls, prompt: str) -> str:
        """For the made-up model: the first words of the first passages, as they stand."""
        found = [
            Fact(about="business", text=text.split(". ")[0].rstrip(".")[:200] + ".", passages=[one])
            for one, kind, text in re.findall(
                r'<passage id="(\w+)" kind="(\w+)">\n(.*?)\n</passage>', prompt, re.DOTALL
            )
            if kind == "text"
        ]
        return cls(facts=found[:3]).model_dump_json()


class Sentence(BaseModel):
    text: Line  # {F1} stands for a figure of ours
    passages: Names


class Written(BaseModel):
    business: list[Sentence]
    earning: list[Sentence]
    changes: list[Sentence]
    risks: list[Sentence]

    @classmethod
    def invented(cls, prompt: str) -> str:
        """For the made-up model: the facts as they are, one figure, and two planted mistakes."""
        facts = re.findall(r'<fact about="\w+" from="([\w ]+)">(.*?)</fact>', prompt)
        plain = [Sentence(text=text, passages=ids.split()) for ids, text in facts]
        wrong = [
            Sentence(text="It has 987,654 invented shops.", passages=facts[0][0].split()),
            Sentence(text="This passage does not exist.", passages=["A999999"]),
        ]
        has_sales = re.search(r"^(F\d+): sales", prompt, re.MULTILINE)
        sales = f"Sales were {{{has_sales[1]}}}." if has_sales else ""
        return cls(
            business=plain[:2],
            earning=[Sentence(text=sales, passages=[])] if sales else [],
            changes=wrong,
            risks=plain[2:4],
        ).model_dump_json()


class Figure(BaseModel):
    """A figure of ours that a sentence can point at. The app writes it, never a model."""

    measure: str  # "sales", "operating_profit" and so on, or "sales_growth", "operating_margin"
    shown: str  # what takes its place in a sentence, with its period and currency
    value: str  # a decimal number, to know which way it goes
    end: str  # of its period
    figures: list[int]  # the stored figures it comes from


class Source(BaseModel):
    """What a sentence of a file rests on: a passage, or a stored figure."""

    text_id: int | None = None
    passage: int | None = None
    figure_id: int | None = None


class Checked(BaseModel):
    section: Section
    text: str
    sources: list[Source]
