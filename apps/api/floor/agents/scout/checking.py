"""Which of the scout's choices count. Pure.

A reason must rest on facts of the list: of that company, and at least one of them new. A choice
that names another fact is thrown away as a whole, because its reason is then made up.
"""

from __future__ import annotations

from collections.abc import Sequence

from floor.agents.ideas.checking import view_problem
from floor.agents.scout.shapes import Choices, Offered, Picked


def picked(answer: Choices, offered: Sequence[Offered], most: int) -> tuple[list[Picked], int]:
    """At most so many, in the scout's order, and how many were thrown away."""
    known = {one.ticker: {fact.id: fact for fact in one.facts} for one in offered}
    found: dict[str, Picked] = {}
    refused = 0
    for one in answer.choices:
        facts, named = known.get(one.company, {}), list(dict.fromkeys(one.facts))
        right = (
            named
            and all(name in facts for name in named)
            and any(facts[name].new for name in named)
        )
        if not right or one.company in found or len(found) == most:
            refused += 1
            continue
        # A reason holds no number and no order, as every view on a card. Without its words the
        # facts that it names still say why.
        words = "" if view_problem(one.why) else one.why
        found[one.company] = Picked(ticker=one.company, named=named, why=words)
    return list(found.values()), refused
