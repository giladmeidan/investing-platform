"""The interface to a model. `claude.py` is the real one, `invented.py` the fake."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel

from floor.llm.problems import Problem


@dataclass(frozen=True)
class Question[Shape: BaseModel]:
    agent: str  # who asks, for the ledger
    model: str
    system: str
    prompt: str
    shape: type[Shape]  # the form the answer must have
    max_tokens: int  # thinking counts too
    effort: Literal["low", "medium", "high"] = "medium"


@dataclass(frozen=True)
class Reply:
    """What came back and was paid for. With a problem, the text is not to be used."""

    text: str
    input_tokens: int
    output_tokens: int
    problem: Problem | None = None


class ModelError(Exception):
    """No reply. `paid`: the model may have worked, so the call may cost something.

    `detail` is for the log, and never holds a text that Anthropic or the SDK wrote.
    """

    def __init__(self, problem: Problem, paid: bool, detail: str) -> None:
        super().__init__(detail)
        self.problem = problem
        self.paid = paid


class Model(Protocol):
    @property
    def source(self) -> str: ...

    def count[S: BaseModel](self, question: Question[S]) -> int:
        """How many tokens the question is. Free, and an estimate."""
        ...

    def send[S: BaseModel](self, question: Question[S]) -> Reply:
        """Asks once. Every call of this can cost money."""
        ...
