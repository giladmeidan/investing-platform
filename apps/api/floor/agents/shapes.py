"""What goes between the steps of a run, and the forms in which a model must answer."""

from __future__ import annotations

import re
from typing import Annotated, Literal, get_args

from pydantic import AfterValidator, BaseModel

from floor.agents.numbers import NumberProblem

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
        """For the made-up model: the facts as they are, one figure, and planted mistakes."""
        facts = re.findall(r'<fact about="\w+" from="([\w ]+)">(.*?)</fact>', prompt)
        plain = [Sentence(text=text, passages=ids.split()) for ids, text in facts]
        wrong = [
            Sentence(text="It has 987,654 invented shops.", passages=facts[0][0].split()),
            Sentence(text="This passage does not exist.", passages=["A999999"]),
        ]
        # The check by code lets these pass. The made-up checker does not.
        unfounded = [
            Sentence(text=text, passages=facts[-1][0].split())
            for text in ("It changed for the better.", "Everybody likes the company.")
        ]
        has_sales = re.search(r"^(F\d+): sales", prompt, re.MULTILINE)
        sales = f"Sales were {{{has_sales[1]}}}." if has_sales else ""
        return cls(
            business=plain[:2],
            earning=[Sentence(text=sales, passages=[])] if sales else [],
            changes=[*plain[-1:], *wrong],
            risks=[*plain[2:4], *unfounded],
        ).model_dump_json()


Judgement = Literal["supported", "partly", "not_supported"]
# What the fact checker makes of a sentence. Only a supported one may stand. The last
# three are code's: the words it quoted are not in the passage, it gave no answer that can be used,
# or the check by code refused a number or a period, and then the checker never got the sentence.
Finding = Literal[
    "supported", "partly", "not_supported", "advice", "no_quote", "no_answer", "by_code"
]
# Why the second try of the analyst does not stand either.
SecondFinding = (
    Finding
    | Literal[
        "unchanged",  # it came back as it was
        "double",  # another sentence says the same
    ]
)


class Verdict(BaseModel):
    """The fact checker's answer on one sentence. The words that decide come first."""

    quotes: list[Line]
    why: Line
    judgement: Judgement
    advice: bool

    @classmethod
    def invented(cls, prompt: str) -> str:
        """For the made-up model: a sentence is supported when it stands in its passages."""
        [sentence] = re.findall(r"<sentence>\n(.*?)\n</sentence>", prompt, re.DOTALL)
        words = " ".join(sentence.rstrip(".").split()[:6])
        passages = " ".join(prompt.partition("</sentence>")[2].split())
        if words in passages:
            why = "The passage has the same words."
            return cls(
                quotes=[words], why=why, judgement="supported", advice=False
            ).model_dump_json()
        why = "The passage says nothing of the kind."
        return cls(quotes=[], why=why, judgement="not_supported", advice=False).model_dump_json()


class Rewrite(BaseModel):
    id: str  # of the sentence it takes the place of
    text: Line  # empty: nothing true can be said
    passages: Names


class Rewritten(BaseModel):
    sentences: list[Rewrite]

    @classmethod
    def invented(cls, prompt: str) -> str:
        """For the made-up model: the first one becomes the words of its passage, others stay."""
        found = re.findall(
            r'<rejected id="(\w+)" part="\w+" passages="([\w ]*)">\n<sentence>\n(.*?)\n</sentence>'
            r'.*?<passage id="\w+"[^>]*>\n(.*?)\n</passage>',
            prompt,
            re.DOTALL,
        )
        given = [
            Rewrite(
                id=one,
                text=sentence if at else passage.split(". ")[-1].rstrip(".")[:200] + ".",
                passages=ids.split(),
            )
            for at, (one, ids, sentence, passage) in enumerate(found)
        ]
        return cls(sentences=given).model_dump_json()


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
    """A sentence of the analyst, with sources that are there."""

    section: Section
    text: str  # as the owner reads it
    sources: list[Source]
    written: str  # as the model wrote it, with {F1} for a figure of ours
    passages: list[str]  # empty: it holds only our figures and words that code knows
    # What the check by code has against a number in it. As it is it never stands.
    refused_as: NumberProblem | None = None


class Judged(BaseModel):
    """What the fact checker found, after code looked at its quotes."""

    finding: Finding
    why: str
    quotes: list[str]


class Second(BaseModel):
    """What the analyst made of a sentence that did not stand."""

    at: int  # which sentence
    text: str | None  # None: the analyst left it out
    sentence: Checked | None  # None: it does not go to the fact checker again
    finding: SecondFinding | None = None  # why not


class Kept(BaseModel):
    """A sentence of the file."""

    sentence: Checked
    quotes: list[str]


class Refused(BaseModel):
    """A sentence that the fact checker did not let stand, and what became of it."""

    sentence: Checked
    first: Judged
    rewritten: str | None  # None: the analyst left it out
    second: SecondFinding | None  # None: the new one stands, or there is none
    second_why: str
    kept_as: int | None  # its place among the kept ones, or None: it was taken out
