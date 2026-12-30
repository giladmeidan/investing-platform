"""A made-up model, for the tests' copy of the app. It costs nothing, and the page says so."""

from __future__ import annotations

import json

from pydantic import BaseModel

from floor.llm.model import Question, Reply


class InventedModel:
    source = "an invented model"

    def count[S: BaseModel](self, question: Question[S]) -> int:
        return len(question.system + question.prompt) // 4 + 1

    def send[S: BaseModel](self, question: Question[S]) -> Reply:
        """Says "ready" to everything, which is all that `make ai-check` asks for."""
        text = json.dumps(dict.fromkeys(question.shape.model_fields, "ready"))
        return Reply(text, self.count(question), output_tokens=20)
