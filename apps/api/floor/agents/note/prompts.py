"""What the editor and the fact checker are asked about a daily note.

A change here, in `shapes.py` or of a model needs a new VERSION and a new evaluation with
`make eval-note-baseline`. The fact checker's question is the one of the company file, so a change
of that one needs it too. A test fails until it is there.
"""

from __future__ import annotations

from collections.abc import Sequence

from floor.agents.ask.prompts import words_for
from floor.agents.checks import HANDLE
from floor.agents.note.material import Material
from floor.agents.note.shapes import Edited
from floor.agents.prompts import CHECK, CHECKER, CHECKER_TOKENS, DATA, WRITER, safe
from floor.agents.shapes import Verdict
from floor.llm.model import Question

VERSION = 2
EDITOR_TOKENS = 6_000

EDIT = f"""\
You are the editor of a short daily note for one investor. Since the last note, companies on the \
investor's list announced something or filed a report. You get passages of the announcements and \
figures of the reports, and write what is new in at most 6 sentences. The investor reads them in a \
minute and checks each one, and a wrong sentence is far worse than none.

{DATA}

What to choose:
- What changes how somebody sees the company comes first: results, an outlook given or changed, a \
large contract, a purchase or sale, a new or leaving head, a product allowed or stopped, a \
lawsuit, an accident, new debt or shares.
- Leave out routine: a meeting's date, an exhibit's list, a form's cover, contact addresses, what \
the company says about itself in every release. If all of it is routine, give no sentences.
- At least one sentence for each company with real news, before a second one for any.

For each sentence:
- `company`: the ticker of the one company it is about. Name no other company of the list.
- `text`: one plain English sentence of at most 300 characters, clear by itself: any other one may \
be taken out later. Name the company. Never "today", "yesterday" or "this week": give the date or \
the period, if the passage does.
- `passages`: the ids of the passages it rests on, usually one, at most three, all of the same \
company. Everything in the sentence must stand in them. Say no more than they do. Keep "may", "in \
part", "expects" and "not yet approved". What the company says of itself, its market, its future \
or the reason for a change is its view: "the company says".
- With every rise or fall say against what, such as "from a year earlier", when the passages do.
- When something that happens once explains much of a change, say it in the same sentence.

Numbers:
- Copy a number of a passage exactly, with its currency, scale and period. Never calculate, round, \
convert or compare, and write no word such as "doubled" unless the passage does.
- Beside every amount and every percentage stands its own period, as the passage or the heading \
above it gives it. If neither does, leave the amount out.
- For the figures of a report, write the id in braces: "The company's sales were {{F1}}, up from \
{{F5}}." The app puts the amount, the currency and the period there. So write no amount, no \
currency, no year and no quarter in such a sentence. Call the company "the company" in it, name \
the figure as the list does, and put nothing else into it. `passages` is empty then. Write growth \
as "Sales growth was {{F6}}."
- When a figure of a report and a passage say the same, use the figure.

Never:
- Say how a share price or a market moved, or why, unless a passage says it in so many words.
- Say or hint what to do with a share, or whether it is cheap, dear, good, safe or bad, or whether \
the news is good or bad for it."""


def question_for_editor(material: Material) -> Question[Edited]:
    mine = dict.fromkeys(
        [
            *(one.company for one in material.passages.values()),
            *material.figure_of.values(),
        ]
    )
    lines = ["Companies with something new:"]
    lines += [f"{ticker}: {safe(material.names[ticker])}" for ticker in mine]
    lines += ["", "<figures>"]
    lines += [
        f"{name}: {material.figure_of[name]}, {words_for(one)}"
        for name, one in material.figures.items()
    ] or ["There are none."]
    lines += ["</figures>", "", "<passages>"]
    for name, one in material.passages.items():
        mark = f'id="{name}" company="{one.company}" from="{one.origin}" kind="{one.kind}"'
        lines.append(f"<passage {mark}>\n{safe(one.place.text)}\n</passage>")
    lines += ["</passages>", "", "Write the note."]
    return Question(
        agent="editor",
        model=WRITER,
        system=EDIT,
        prompt="\n".join(lines),
        shape=Edited,
        max_tokens=EDITOR_TOKENS,
        effort="medium",
    )


def question_for_checker(
    company: str, text: str, written: str, passages: Sequence[str], material: Material
) -> Question[Verdict]:
    """The company file's fact checker. It gets one sentence and its passages, nothing else."""
    lines = [f"Company: {company}", "", f"<sentence>\n{safe(text)}\n</sentence>", ""]
    if figures := dict.fromkeys(HANDLE.findall(written)):
        lines.append("Our own code put these figures into the sentence, so they are right:")
        lines += [f"- {words_for(material.figures[name])}" for name in figures]
        lines.append("")
    for name in passages:
        one = material.passages[name]
        if one.place.before:
            lines.append(f"<above>\n{safe(one.place.before)}\n</above>")
        elif one.over and one.kind == "text":
            words = "\n".join(text for _, text in one.over)
            lines.append(f"<above>\n{safe(words)}\n</above>")
        mark = f'from="{one.origin}" kind="{one.kind}"'
        lines.append(f"<passage {mark}>\n{safe(one.place.text)}\n</passage>")
    lines += ["", "Judge the sentence."]
    return Question(
        agent="fact checker",
        model=CHECKER,
        system=CHECK,
        prompt="\n".join(lines),
        shape=Verdict,
        max_tokens=CHECKER_TOKENS,
        effort="medium",
    )
