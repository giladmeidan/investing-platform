"""`make eval-ideas-again PART=weak`: a corrected check on answers that were paid for and missed a
mark. No network and no cost. When the marks are met now, they become the baseline. A changed
question has no answer there, and needs a paid run.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import cast

from floor.agents.ideas.evals import (
    PARTS,
    Baseline,
    Result,
    ask_part,
    baseline_file,
    missed,
    total,
)
from floor.agents.ideas.prompts import VERSION
from floor.core.settings import Settings
from floor.evals import check_lines, check_marks, marks_missed
from floor.llm.ask import Asker
from floor.llm.ledger import Run
from floor.llm.recordings import MissingRecording
from tests.test_evals import Replayed


def again(kept: Path, baseline: Path, part: str) -> list[str]:
    """What is still not good enough."""
    [name] = [one for one in PARTS if one == part]
    old = Baseline.model_validate_json(kept.read_text())
    results: list[Result] = []
    try:
        ask = cast(Asker, Replayed(old.answers))
        looked = ask_part(name, ask, Run("test"), Settings(), results)
    except MissingRecording as error:
        return [str(error)]
    for one in results:
        print("\n  ".join([f"{one.id}:", *one.lines]))
    print("\n".join(check_lines(looked)))
    marks, checks = total(results), check_marks(looked)
    problems = [*missed(marks), *(marks_missed(checks) if looked else [])]
    if old.version != VERSION:
        problems.append("the questions have another version")
    if not problems:
        cases = {one.id: one.marks for one in results}
        new = old.model_copy(update={"marks": marks, "cases": cases, "checks": checks})
        words = json.dumps(new.model_dump(mode="json"), indent=2, sort_keys=True)
        baseline.write_text(words + "\n")
    return problems


if __name__ == "__main__":
    part = sys.argv[1] if len(sys.argv) > 1 else ""
    if part not in PARTS:
        sys.exit(f"Name one part: {', '.join(PARTS)}")
    file = baseline_file(part)
    left = again(file.with_suffix(".missed.json"), file, part)
    sys.exit("\n".join(f"NOT GOOD ENOUGH: {one}" for one in left) or None)
