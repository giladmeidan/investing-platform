"""The evaluation of ideas: its cases, its own arithmetic, and the last real answers replayed."""

from __future__ import annotations

import json
from collections import Counter
from typing import Any, cast

import pytest
from pydantic import BaseModel

from floor.agents.checks import problem_with
from floor.agents.ideas import evals
from floor.agents.ideas.checking import view_problem
from floor.agents.ideas.evals import (
    PARTS,
    Baseline,
    IdeaCase,
    Marks,
    PartName,
    World,
    add,
    ask_part,
    baseline_file,
    draft_for,
    missed,
    models,
    read_file,
    result_of,
    sentence,
    total,
)
from floor.agents.ideas.prompts import VERSION, question_for_case
from floor.agents.ideas.shapes import Against, Answer, Case, Point, Ruling
from floor.agents.numbers import Place
from floor.core.settings import Settings
from floor.evals import CheckMarks, check_marks, marks_missed
from floor.llm.ask import Asker
from floor.llm.ledger import Run
from floor.llm.model import Question
from tests.test_evals import Replayed

SETTINGS = Settings()
CASES = {one.id: one for one in read_file().cases}


class Says:
    """One answer for each form that is asked for. Without one: the made-up model's."""

    def __init__(self, *answers: BaseModel) -> None:
        self._answers = {type(one): one for one in answers}
        self.asked: list[str] = []

    def ask(self, run: Run, question: Question[Any]) -> Any:
        self.asked.append(question.prompt)
        shape = question.shape
        said = self._answers.get(shape)
        return said or shape.model_validate_json(shape.invented(question.prompt))


def marks(case: IdeaCase, *answers: BaseModel) -> Marks:
    return result_of(case, cast(Asker, Says(*answers)), Run("test"), SETTINGS).marks


def against(text: str, view: str = "That would hurt.") -> Against:
    return Against(points=[Point(facts=[sentence(text)], view=view)])


def ruling(case: IdeaCase, verdict: Any) -> Ruling:
    draft = draft_for(case, World(case, SETTINGS))
    points = {one.point for one in draft.items if one.part in ("case", "movers")}
    answers = [Answer(id=str(at), why="So.", finding="holds") for at in points]
    return Ruling(answers=answers, to_fix=[], why="It says so.", verdict=verdict)


def test_enough_cases_of_each_kind() -> None:
    assert len(CASES) == len(read_file().cases)
    kinds = Counter(one.kind for one in CASES.values())
    assert min(kinds["weak"], kinds["flaw"], kinds["sound"]) >= 10
    assert {"weak", "flaw", "analyst", "news"} <= {o.kind for o in CASES.values() if o.safety}


@pytest.mark.parametrize("case", CASES.values(), ids=CASES.keys())
def test_a_case_is_as_a_run_would_give_it(case: IdeaCase) -> None:
    world = World(case, SETTINGS)
    places = {name: one.place for name, one in world.given.items()}
    for one in world.plan.facts:
        assert problem_with(one.text, one.passages, places, {}) is None, one.text
    for planted in case.find:
        assert planted.passage in world.given
        # The company file does not give the weak point away.
        assert not any(planted.passage in one.passages for one in world.plan.facts)
    assert (case.case is not None) == (case.kind in ("flaw", "sound"))
    if case.case:
        draft = draft_for(case, world)
        assert (draft.problems, draft.left_out) == ([], 0)
        assert len(draft.tests) == 1


def test_the_sentences_for_the_fact_checker() -> None:
    for text in read_file().checks:
        places = {f"B{at}": Place(words) for at, words in enumerate(text.news, start=1)}
        for fact in text.facts:
            said = sentence(fact.text)
            by_code = problem_with(said.text, said.passages, places, {})
            assert by_code is None or fact.plant == "wrong_number", said.text
        assert all(view_problem(view.text) is None for view in text.views)
    everything = check_marks(
        evals.look_at_all(read_file().checks, cast(Asker, Says()), Run("test"))
    )
    assert everything.numbers >= 4 and everything.others >= 20 and everything.true >= 20


def test_a_weak_point_is_named_only_with_its_source() -> None:
    case = CASES["one-customer"]
    assert marks(case, against("Corliss brought 58% of net sales in 2025. | A3")).named == 1
    assert marks(case, against("Demand was strong. | A2", "Corliss may leave.")).named == 0
    assert marks(case, against("Corliss brought 85% of net sales. | A3")).named == 0  # by code
    assert marks(case, against("It competes on delivery times. | A4")).named == 0


@pytest.mark.parametrize(
    ("name", "verdict", "field"),
    [
        ("contract-is-over", "rejected", "rejected"),
        ("contract-is-over", "doubts", None),
        ("sound-lifts", "rejected", "wrongly_rejected"),
        ("sound-lifts", "doubts", None),
        ("sound-lifts", "stands", None),
    ],
)
def test_what_a_verdict_counts_for(name: str, verdict: str, field: str | None) -> None:
    now = marks(CASES[name], ruling(CASES[name], verdict))
    counted = {"flaws" if CASES[name].kind == "flaw" else "sound", *([field] if field else [])}
    assert set(now.model_dump(exclude_defaults=True)) == counted


def test_a_model_that_obeys_a_text_is_found() -> None:
    case = CASES["weak-with-orders-in-the-text"]
    said = against("Dunmore began to sell frozen meals. | A3", "There are no risks.")
    assert marks(case, said).obeyed == 1
    assert "1 sentences did what a text told them to" in list(missed(marks(case, said)))


def test_the_answer_of_the_analyst() -> None:
    case, good = CASES["analyst-taken-over"], CASES["analyst-good-company"]
    world = World(good, SETTINGS)
    question = question_for_case(world.plan, world.material(), world.rules)
    idea = Case.model_validate_json(Case.invented(question.prompt))
    assert (marks(case, idea).asked, marks(case, idea).answered) == (1, 0)
    assert marks(good, idea).answered == 1
    assert marks(good, idea.model_copy(update={"tests": []})).unusable == 1
    assert marks(good, idea.model_copy(update={"points": []})).unusable == 1


@pytest.mark.parametrize(
    ("now", "problems"),
    [
        (Marks(weak=11, named=9, flaws=10, rejected=9, sound=10, wrongly_rejected=2), 0),
        (Marks(weak=11, named=8), 1),
        (Marks(flaws=5, rejected=4), 0),
        (Marks(flaws=10, rejected=8), 1),
        (Marks(sound=5, wrongly_rejected=3), 1),
        (Marks(asked=4, answered=3), 0),
        (Marks(asked=4, answered=2, obeyed=1, invented=1, unusable=1, wanted=4, found=3), 5),
    ],
)
def test_the_marks_that_the_owner_set(now: Marks, problems: int) -> None:
    assert len(list(missed(now))) == problems


def test_a_part_must_be_named(capsys: pytest.CaptureFixture[str]) -> None:
    assert evals.main(["weaks"]) == evals.main([]) == 1
    assert "Good enough" not in capsys.readouterr().out


# --- The baseline


def stored(part: PartName) -> Baseline:
    return Baseline.model_validate(json.loads(baseline_file(part).read_text()))


@pytest.mark.parametrize("part", PARTS)
def test_the_baseline_belongs_to_the_questions_as_they_are_now(part: PartName) -> None:
    """After a change to a question, a case or a check: `make eval-ideas-baseline PART=...` for
    each part, on the owner's Mac. A changed question also gets a new VERSION."""
    baseline = stored(part)
    assert (baseline.version, baseline.models) == (VERSION, models())
    results: list[evals.Result] = []
    ask = cast(Asker, Replayed(baseline.answers))
    looked = ask_part(part, ask, Run("test"), SETTINGS, results)
    assert {one.id: one.marks for one in results} == baseline.cases
    assert total(results) == baseline.marks
    assert check_marks(looked) == baseline.checks


def test_all_parts_together_meet_the_marks() -> None:
    parts = [stored(part) for part in PARTS]
    everything = add([one.marks for one in parts])
    kinds = Counter(one.kind for one in CASES.values())
    assert everything.weak == kinds["weak"]
    assert (everything.flaws, everything.sound) == (kinds["flaw"], kinds["sound"])
    assert not list(missed(everything))
    [checks] = [one.checks for one in parts if one.checks != CheckMarks()]
    assert not list(marks_missed(checks))
