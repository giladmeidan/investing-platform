"""`make ai-check`: one tiny real call, through the limit and the ledger like every other.

With `--record` its answers are printed as the recording that the tests replay.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from typing import Literal

import httpx2
from pydantic import BaseModel
from sqlalchemy import Engine, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from floor.core.database import get_engine
from floor.core.settings import Settings, get_settings
from floor.llm.ask import asker, model_of
from floor.llm.ledger import Run, limits_of, spent_in_month
from floor.llm.model import Model, Question
from floor.llm.models import AiCall
from floor.llm.problems import AiError
from floor.llm.recordings import Recorder


class Ready(BaseModel):
    word: Literal["ready"]


QUESTION = Question(
    agent="ai-check",
    model="claude-haiku-5-5",
    system="You help to test a program.",
    prompt="Answer with the word: ready",
    shape=Ready,
    max_tokens=1000,  # thinking counts too; at most 0.05 cents
    effort="low",
)

TURN_ON = """\
Add this line to the file .env, with the key from the Claude Console, then run make start:
  FLOOR_ANTHROPIC_API_KEY=<your key>"""


def check(engine: Engine, settings: Settings, model: Model) -> tuple[bool, list[str]]:
    run = Run("test")
    good, said = False, []
    try:
        asker(engine, settings, model).ask(run, QUESTION)
        good = True
        said.append(f"The call worked: {model.source} answered.")
    except AiError as error:
        said.append(f"No answer. {error}")
    with Session(engine) as session:
        call = session.scalars(select(AiCall).where(AiCall.run_id == run.id)).one()
        month = spent_in_month(session, "test", datetime.now(UTC))
    if call.state != "stopped":
        tokens = f"{call.input_tokens} tokens in, {call.output_tokens} out"
        known = tokens if call.input_tokens is not None else "the highest it can have been"
        said.append(f"This call: {call.cost:.6f} USD ({known if call.cost else 'nothing paid'}).")
    limit = limits_of(settings).month["test"]
    said.append(f"Testing this month: {month:.6f} of {limit} USD.")
    said.append("It is on the Floor activity screen.")
    return good, said


def main(arguments: list[str]) -> int:
    settings = get_settings()
    recorder = Recorder(httpx2.HTTPTransport()) if arguments == ["--record"] else None
    try:
        model = model_of(settings, recorder)
        good, said = check(get_engine(), settings, model)
    except AiError as error:  # there is no model to ask
        print(f"{error}\n{TURN_ON}", file=sys.stderr)
        return 1
    except SQLAlchemyError as error:
        print(f"Stopped: the database did not take it ({type(error).__name__}).", file=sys.stderr)
        return 1
    # Beside a recording, words for people go to the other output.
    print("\n".join(said), file=sys.stderr if recorder else sys.stdout)
    if recorder and good:
        print(json.dumps(recorder.kept, indent=2, sort_keys=True))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
