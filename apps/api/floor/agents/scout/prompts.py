"""What the scout is asked. Titles and texts of announcements stand between marks, as data
(invariant 4).

Any change here, in `shapes.py` or of the model needs a new VERSION, and a new evaluation with
`make eval-scout-baseline` (ADR-003). A test fails until both are there.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from floor.agents.ideas.prompts import NEVER
from floor.agents.prompts import DATA, WRITER, safe
from floor.agents.scout.shapes import Choices, Offered
from floor.llm.model import Question

VERSION = 1
SCOUT = WRITER
SCOUT_TOKENS = 6_000  # thinking counts too

CHOOSE = f"""\
You are the scout of a small research floor that works for one private investor. You get a list \
of companies that the investor follows, and what our code noted about each since the last look. \
Choose which of them are worth working out now.

{DATA}

What happens with a choice: an analyst reads the company's reports and announcements in full and \
looks for a reason to buy the share, for up to three months around a dated event, or for six \
months to three years. A challenger then tries to break it. That takes much of a small budget, so \
a company that is chosen for nothing costs the investor a better one.

Worth it is something new that could change what the share is worth to an owner, and that the \
market may have judged too low or not taken in yet. For example:
- Results, a contract, an approval or a purchase that is large for this company.
- A fall of the price beyond its usual size while the business, as far as the facts say, goes on \
as before or better.
- A price that asks for fewer years of profit than at any of its last year ends, together with \
sales or margins that do not fall.

Not worth it:
- Routine: votes at a meeting, dates of a presentation, a director who comes or goes, a \
dividend as always, new debt that takes the place of old, papers without content.
- A price that only moved, with nothing beside it that makes it a reason to buy.
- News that plainly speaks against owning the share, with nothing that speaks for it.
- Something of last year that is only told again.

In many weeks nothing is worth it, and then an empty list is the right answer. Never choose one \
only because there is room.

`choices`: the best first, at most as many as you are told. For each:
- `facts`: the ids of the facts that make it worth it, at most four, of this company only, and at \
least one that is new. Do not take one that does not matter.
- `why`: one sentence of at most 250 characters: what makes these facts worth a closer look. It is \
your judgement and reads as one ("this could", "that suggests"). It holds no number, amount or \
date, not even in words, and brings in nothing that the named facts do not say, also when you know \
more about the company.
- `company`: its id.

{NEVER}"""

# The owner's reasons from the list of T015. Never their own words.
REASONS = {
    "new_to_me": "it showed something new",
    "both_sides": "both sides were clear",
    "good_timing": "it came at a good time",
    "weak_case": "the case was weak",
    "too_risky": "too risky",
    "wrong_time_frame": "the time frame does not suit",
    "not_my_kind": "not my kind of company",
}


def question_for_scout(
    offered: Sequence[Offered], most: int, reasons: Mapping[str, int]
) -> Question[Choices]:
    lines: list[str] = []
    told = [f"- {words}: {reasons[key]}" for key, words in REASONS.items() if reasons.get(key)]
    if told:
        lines += ["What the investor said of earlier ideas, and how often. A hint, not a rule:"]
        lines += [*told, ""]
    for one in offered:
        lines.append(f'<company id="{safe(one.ticker)}" name="{safe(one.name)}">')
        for fact in one.facts:
            new = "yes" if fact.new else "no"
            lines.append(f'<fact id="{fact.id}" new="{new}">{safe(fact.text)}</fact>')
            if fact.begins:
                lines.append(f'<begins of="{fact.id}">\n{safe(fact.begins)}\n</begins>')
        lines.append("</company>")
    lines += ["", f"Choose at most {most}, or none."]
    return Question(
        agent="scout",
        model=SCOUT,
        system=CHOOSE,
        prompt="\n".join(lines),
        shape=Choices,
        max_tokens=SCOUT_TOKENS,
        effort="medium",
    )
