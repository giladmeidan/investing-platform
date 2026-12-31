"""A made-up model, for the tests' copy of the app. No money is spent.

Its calls are counted with the prices of the model asked for, so that the limits can be tried.
The page names it as the source of each call.
"""

from __future__ import annotations

import json

from pydantic import BaseModel

from floor.llm.model import Question, Reply


class InventedModel:
    source = "an invented model"

    def count[S: BaseModel](self, question: Question[S]) -> int:
        return len(question.system + question.prompt) // 4 + 1

    def send[S: BaseModel](self, question: Question[S]) -> Reply:
        """A form can bring its own made-up answer. To any other one it says "ready", which is
        all that `make ai-check` asks for."""
        invented = getattr(question.shape, "invented", None)
        if invented:
            text: str = invented(question.prompt)
        else:
            text = json.dumps(dict.fromkeys(question.shape.model_fields, "ready"))
        return Reply(text, self.count(question), output_tokens=20)
