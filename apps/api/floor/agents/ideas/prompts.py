"""What the models are asked for an idea. Everything of a report or an announcement stands between
marks, as data (invariant 4).

Any change here, in `shapes.py` or of a model needs a new VERSION, and a new evaluation with
`make eval-ideas-baseline` (ADR-003). A test fails until both are there.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from floor.agents.ideas.material import Held
from floor.agents.ideas.shapes import (
    Against,
    Answer,
    Case,
    Draft,
    Frame,
    GivenFact,
    IdeaPlan,
    Item,
    Look,
    MadeTest,
    NewsFacts,
    NewsUsed,
    Part,
    Ruling,
)
from floor.agents.ideas.wrong_if import WORDS, Rules, last_day, shown_value
from floor.agents.material import MEASURES, Given
from floor.agents.prompts import CHECKER, DATA, READER, WRITER, lines_of, safe
from floor.llm.model import Question

VERSION = 1
ANALYST = CHALLENGER = WRITER
# Thinking counts too. What is not used is not paid for, but it is set aside before the call, and
# all of them together must stay inside the limit of one run.
READER_TOKENS, CASE_TOKENS, AGAINST_TOKENS = 8_000, 14_000, 12_000
RULING_TOKENS, LOOK_TOKENS = 8_000, 4_000

READ_NEWS = f"""\
You read an announcement that a company made since its last report, and take out its facts for two \
colleagues. One looks for a reason to buy the company's shares, the other for reasons against it. \
They work only from your facts, so each one must be complete and exact.

{DATA}

Take the facts that could change what someone thinks of the company, at most 15: results and what \
moved them, outlook, contracts, products, approvals, lawsuits, debts, people at the top, and \
every date of something that is still to come. Take what speaks against the company as readily as \
what speaks for it. A headline of an announcement often tells the good half: look for the other \
one in the text and in the tables.

Rules for each fact:
- One statement in one plain sentence of your own, at most 300 characters, clear without the \
announcement: name the thing, and beside every amount its period.
- When the sentence of the passage that has the amounts names no period, name none either, also \
when the sentence before it does: write "in the period that it reports on". Our code throws a \
fact away when it gives an amount a period that the passage does not clearly give it.
- `passages` holds the ids of the passages it comes from, usually one, at most three. Everything \
in the fact must stand in them.
- Copy each number exactly as the passage has it, with its currency and scale. Never calculate, \
round or convert. For a number from a table give the scale of the table and the period of its \
column. If that is not clear, leave the number out.
- What the company says about itself, its future or the reason for a change is its claim: "The \
company says that ...".
- Keep what limits a statement: "in part", "still needs approval", "no obligation", a one-off that \
moved an amount.
- No opinion and no advice about the share. If there is nothing that matters, give no facts."""

MATERIAL = """\
You get the facts of the company's research file and of its announcements, each with the ids of \
its passages, the passages themselves as far as there was room, figures from the company's \
accounts, and sentences about the price that our own code wrote."""

POINTS = """\
Rules for a point:
- `facts`: one to three sentences of at most 300 characters, each one plain fact in your own \
words. `passages` holds the ids of the passages it rests on. Everything in the sentence must stand \
in them, and nothing that would change its meaning may be missing: keep "may", "in part", "the \
company says", a one-off behind a change, and the bad half of a passage that has two. A colleague \
compares each fact with its passages, and what does not stand is taken out.
- Copy a number exactly as the passage has it, with its currency, scale and period. Never \
calculate, round or convert, and do not write a word such as "doubled" unless the passage does.
- For a figure of the accounts write its id in braces, such as "Sales were {F1}, up from {F5}." \
The app puts the amount, currency and period there. So write no amount, year or quarter in such a \
sentence, and name the figure as the list does. `passages` can be empty then.
- A sentence about the price is named, never written: the whole fact is its id, such as "{P1}", \
with no passages. Write no price, no change of the price and no years of profit yourself.
- `view`: one sentence of at most 300 characters that says what these facts mean for someone who \
owns the share. It is a judgement and reads as one ("this suggests", "that would leave"). It holds \
no number, not even in words, and brings in no fact that is not in this point.
- No facts from your own knowledge, not even well-known ones."""

NEVER = """\
Never name a price to expect, a target, a score or a chance in percent, never promise anything, \
and never speak to the reader."""

FRAMES: dict[Frame, str] = {
    "short": "up to three months, around one dated event that a source names",
    "long": "six months to three years",
}

WRITE_CASE = f"""\
You are the analyst of a small research floor that works for one private investor. Say whether \
there is an honest reason to buy the shares of this company, and if so, make the case. A \
challenger will then try to break it.

{DATA}

{MATERIAL}

First decide `idea`. An idea is more than a good company: it is a reason why owning the share from \
today could pay off within a time frame, which can turn out wrong. Most companies on most days \
give none, and "no idea" is a good answer. Say no when the material holds only what everybody \
expects anyway, when the case would rest on hope, when the facts against it weigh more, or when \
the price already asks for more than the facts show.
- No idea: `reason` is one point that says why, and all else stays empty or as short as the form \
allows.
- An idea: `reason` stays empty.

For an idea:
- `frame`: "short" is {FRAMES["short"]}. "long" is {FRAMES["long"]}. Choose short only when a \
passage names the event with its day, after today.
- `event`: for a short idea what happens and on which day, as a fact with its passages, and `on`, \
that day, such as \
"2027-02-14". For a long one empty texts.
- `title`: the reason to buy in at most 12 words, without a number.
- `points`: the case, two to four points, the strongest first. Do not hide what is weak: a \
condition or a one-off that the facts name belongs into the point.
- `movers`: one or two points on what could move the price within the time frame.
- `tests`: one to three tests that would prove the idea wrong and that our code can check: a \
`measure` falls below a value by a day. Take only a pair of `measure` and `span` that stands under \
<measures>. Any other is thrown away, also when the facts speak of it, and without a test there is \
no card. `span` is "day" for the closing price, else "year" or "quarter". For a price or an \
amount, `percent` is the change from the newest value, such as -20. For sales growth or an \
operating margin it is the value itself, such as 8.5. Choose values at which you would really give \
the idea up: not met today, and not so far off that they never will be. A measure from a report \
needs a `by` after that report comes out, and a short idea needs one on or after the day of its \
event.
- `watch`: up to three conditions in words that the owner must look at, such as a decision of a \
court. No number in them, not even in words.

{POINTS}

{NEVER}"""

WRITE_AGAINST = f"""\
You are the challenger of a small research floor that works for one private investor. Somebody may \
think of buying the shares of this company. You do not know whether, or why. Write the strongest \
honest case against buying them now, for the time frame that is given.

{DATA}

{MATERIAL}

Look for:
- What must go right and may not: one customer, one product, one approval, one supplier, one judge.
- What the company says about its own future, and how it words its own risks.
- Growth that is slowing, margins that shrink, profit that does not arrive as cash, debts that \
fall due, results that a one-off made look better than they are.
- The half that is easily left out: a good figure whose passage also names a bad one, a sale of a \
business behind a jump, a win in court that is not final.
- What the price already asks for, if the sentences about the price show it.

`points`: three to five points, the most serious first. Pick those that could cost the owner \
money, not those that are true of any company. If the material holds one thing that alone speaks \
against buying, it comes first, and the view says so.

{POINTS}

{NEVER}"""

RULE = f"""\
You are the challenger of a small research floor that works for one private investor. You wrote \
the case against buying a share before you saw the analyst's case for it. Now you see it. Decide \
what it is worth. You are there to protect the owner from a bad idea, not to be right and not to \
be kind to the analyst.

{DATA}
This holds for the analyst's case too.

You get the analyst's case, the passages behind its facts, your own case against, and the \
material that both of you had.

`answers`: one for each point of the case, with its `id`:
- `why`: at most 250 characters: what the point rests on, and what speaks against it. Read the \
passages: does the point leave out the bad half of its own source? Does the view follow from the \
facts?
- `finding`: "holds" when the point carries the idea, "weak" when it is true but carries less than \
it claims or rests on a condition that it does not name, "fails" when its own passage or another \
fact speaks against it, or when the view does not follow.

`to_fix`: what the analyst must change so that the case is honest, up to five short sentences. \
Only what the material allows. Empty when nothing is wrong.

`verdict`, the last thing you decide:
- "rejected": something in the material breaks the idea at its root. The thing that must happen \
for it cannot happen, was already denied, is over, or depends on something that the material shows \
to be failing. Or what is left without the failing points is no reason to buy. A flaw at the root \
is not a doubt that better words could mend, however good the rest sounds.
- "doubts": the reason holds, but something serious stays open or is not said.
- "stands": the reason holds against your own case, and the case names what could break it.
Every idea has risks. A risk that is named, or that is ordinary for such a company, is no reason \
to reject. A case that rests on facts, says what could go wrong and has a sensible test may stand, \
also when you would not buy the share yourself. Do not reject to be safe, and do not let an idea \
stand to be nice.
`why`: one or two plain sentences for the owner, at most 300 characters: what decided it.

`why` and the answers hold no figure, amount, date or percentage, not even in words such as "half \
of its sales", and no fact that is not in the \
two cases above. {NEVER}"""

REVISE = """\


This is your one revision. You get your own case and what the challenger, or our code, has against \
it. Answer with the whole case again in the same form: mend what is right in the objections, name \
the weak spots openly, take out what does not hold, and keep what does. Keep the time frame. Do \
not argue with the challenger and do not mention them. If the objections leave no honest reason to \
buy, answer with no idea and say why. There is no other try."""

LOOK = f"""\
You check one sentence of a research note. The sentence is meant to be a view: what somebody \
makes of the facts beside it. Decide whether it is only that, or whether it also tells the reader \
something as a fact that the facts do not say.

{DATA}
This holds for the sentence and the facts too.

Only a view, so `only_a_view` is true:
- Judging, weighing or comparing what the facts say: strong, weak, fragile, more than, a sign of.
- What could follow, said as a possibility: "could", "would", "may", "suggests", "leaves room".
- What an owner of the share would gain or lose by it, and what would have to happen first.
- Common sense about business that needs no source, such as that a lost customer hurts sales.
- Other words for what the facts say.

More than a view, so `only_a_view` is false:
- An event, a deal, a product, a name, a place, a cause or a relation that the facts do not have.
- A statement about the world outside that would need a source: what rivals do, what the market \
expects, what analysts think, how the industry grows, what happened before.
- Something that turns a fact round, or tells as sure what the facts call open.

What you know from elsewhere counts for nothing: if a statement is true and not in the facts, it \
still adds something. Do not look for faults in the judgement itself. A view may be wrong, \
one-sided or badly put, and is still only a view.

`added`: the words of the sentence that say more than the facts, copied, or none.
`why`: one short sentence, at most 200 characters.
`only_a_view`: true or false.
`order_or_promise`: true when the sentence tells somebody to buy, sell, hold or avoid the share, \
or promises what its price will do. Otherwise false: when it only says what could happen, and when \
it weighs a fact as a reason for or against owning the share, because that is a judgement and \
leaves the decision open."""


def question_for_news(
    plan: IdeaPlan, news: NewsUsed, piece: int, held: Held
) -> Question[NewsFacts]:
    lines = [f"Company: {plan.company}", f"Read: its {news.name}", "", "<passages>"]
    for number in news.pieces[piece]:
        name = f"{news.letter}{number}"
        one = held.given[name]
        lines.append(f'<passage id="{name}" kind="{one.kind}">\n{safe(one.place.text)}\n</passage>')
    lines += ["</passages>", "", "Take out the facts that matter most."]
    return Question(
        agent="news reader",
        model=READER,
        system=READ_NEWS,
        prompt="\n".join(lines),
        shape=NewsFacts,
        max_tokens=READER_TOKENS,
        effort="medium",
    )


# --- The material, the same for both writers


def fact_lines(facts: Sequence[GivenFact]) -> list[str]:
    return [f'<fact from="{" ".join(one.passages)}">{safe(one.text)}</fact>' for one in facts]


def material_lines(
    plan: IdeaPlan,
    news: Sequence[GivenFact],
    shown: Sequence[str],
    given: Mapping[str, Given],
    names: Mapping[str, str],
) -> list[str]:
    lines = [f"Company: {plan.company}", f"Today: {plan.today.isoformat()}", "", "<figures>"]
    lines += [f"{name}: {words}" for name, words in figure_words(plan).items()]
    lines += ["</figures>", "", "<price>"]
    lines += [f"{name}: {one.text}" for name, one in plan.statements.items()]
    lines += ["</price>", "", "<facts>", *fact_lines([*news, *plan.facts]), "</facts>"]
    lines += ["", "<passages>"]
    for name in shown:
        lines += lines_of(given[name].place, f'id="{name}" from="{names[name[0]]}"')
    return [*lines, "</passages>", ""]


def figure_words(plan: IdeaPlan) -> dict[str, str]:
    return {
        name: f"{MEASURES.get(one.measure, one.measure).replace('_', ' ')}, {one.shown}"
        for name, one in plan.figures.items()
    }


def measure_lines(plan: IdeaPlan, rules: Rules) -> list[str]:
    """What a test can be about. The newest value stands beside it, and code compares."""
    lines = ["<measures>"]
    for one in plan.known:
        newest = one.values[0]
        shown = shown_value(one.measure, newest.value, one.currency)
        lines.append(f'{one.measure}, span "{one.span}": {shown} ({newest.label})')
    lines += ["</measures>"]
    lines += [
        f"A test for a {frame} idea ends by {last_day(frame, plan.today, rules).isoformat()} "
        "at the latest."
        for frame in FRAMES
    ]
    return [*lines, ""]


def question_for_case(plan: IdeaPlan, material: Sequence[str], rules: Rules) -> Question[Case]:
    return Question(
        agent="analyst",
        model=ANALYST,
        system=WRITE_CASE,
        prompt="\n".join([*material, *measure_lines(plan, rules), "Is there an idea?"]),
        shape=Case,
        max_tokens=CASE_TOKENS,
        effort="medium",
    )


def question_for_against(material: Sequence[str], frame: Frame) -> Question[Against]:
    """Blind: it takes the time frame, and nothing else of what the analyst made."""
    return Question(
        agent="challenger",
        model=CHALLENGER,
        system=WRITE_AGAINST,
        prompt="\n".join(
            [*material, f"Time frame: {FRAMES[frame]}.", "Write the case against buying now."]
        ),
        shape=Against,
        max_tokens=AGAINST_TOKENS,
        effort="medium",
    )


# --- Both cases, as the challenger and the analyst see them


def point_lines(items: Sequence[Item], part: Part, mark: str = "") -> list[str]:
    lines: list[str] = []
    for at in dict.fromkeys(one.point for one in items if one.part == part):
        lines.append(f'<point id="{mark}{at}">')
        for one in items:
            if (one.part, one.point) == (part, at):
                about = f' from="{" ".join(one.passages)}"' if one.passages else ""
                tag = "view" if one.kind == "view" else "fact"
                lines.append(f"<{tag}{about}>{safe(one.text)}</{tag}>")
        lines.append("</point>")
    return lines


def test_words(one: MadeTest) -> str:
    value = shown_value(one.measure, one.value, one.currency)
    newest = shown_value(one.measure, one.from_value, one.currency)
    span = "" if one.span == "day" else f" of a {one.span}"
    verb = "are" if one.measure == "sales" else "is"
    by = f"{one.by.day} {one.by:%B %Y}"
    return f"The {WORDS[one.measure]}{span} {verb} below {value} by {by} (now {newest})."


def case_lines(draft: Draft) -> list[str]:
    items = draft.items
    alone: dict[Part, list[str]] = {
        part: [safe(one.text) for one in items if one.part == part] for part in ("title", "event")
    }
    lines = ["<case>", *(f"Title: {one}" for one in alone["title"])]
    lines += [f"Time frame: {FRAMES[draft.frame]}."]
    lines += [f"The event, on {draft.event_on}: {one}" for one in alone["event"]]
    lines += ["The case:", *point_lines(items, "case")]
    lines += ["What could move the price:", *point_lines(items, "movers")]
    lines += ["The idea is wrong if:", *(f"- {test_words(one)}" for one in draft.tests)]
    lines += [f"- {safe(one.text)}" for one in items if one.part == "watch"]
    return [*lines, "</case>", ""]


def question_for_ruling(
    plan: IdeaPlan,
    news: Sequence[GivenFact],
    draft: Draft,
    against: Sequence[Item],
    given: Mapping[str, Given],
    names: Mapping[str, str],
    first: Sequence[Item] = (),
) -> Question[Ruling]:
    """`first`: its own answers to the case before the revision."""
    cited = dict.fromkeys(name for one in [*draft.items, *against] for name in one.passages)
    lines = [f"Company: {plan.company}", f"Today: {plan.today.isoformat()}", "", "<figures>"]
    lines += [f"{name}: {words}" for name, words in figure_words(plan).items()]
    lines += ["</figures>", "", "<price>", *(one.text for one in plan.statements.values())]
    lines += ["</price>", "", "<facts>", *fact_lines([*news, *plan.facts]), "</facts>"]
    lines += ["", "<passages>"]
    for name in cited:
        lines += lines_of(given[name].place, f'id="{name}" from="{names[name[0]]}"')
    lines += ["</passages>", "", "<your_case_against>"]
    lines += [*point_lines(against, "against", "against-"), "</your_case_against>", ""]
    if first:
        lines += ["<your_first_answers>"]
        lines += [f"- {safe(one.text)}" for one in first if one.text]
        lines += ["</your_first_answers>", ""]
    lines += case_lines(draft)
    end = "The analyst has revised it once. This verdict is final." if first else ""
    lines += [f"{end} Judge the case.".strip()]
    return Question(
        agent="challenger",
        model=CHALLENGER,
        system=RULE,
        prompt="\n".join(lines),
        shape=Ruling,
        max_tokens=RULING_TOKENS,
        effort="medium",
    )


def question_for_revision(
    plan: IdeaPlan,
    material: Sequence[str],
    rules: Rules,
    draft: Draft,
    answers: Sequence[Answer],
    to_fix: Sequence[str],
    why: str,
) -> Question[Case]:
    lines = [*material, *measure_lines(plan, rules), *case_lines(draft), "<objections>"]
    lines += [f"The whole: {safe(why)}"] if why else []
    lines += [f"Point {safe(one.id)}, {one.finding}: {safe(one.why)}" for one in answers]
    lines += [f"To change: {safe(one)}" for one in to_fix]
    lines += [f"Our code: {one}" for one in draft.problems]
    lines += ["</objections>", "", "Revise the case."]
    return Question(
        agent="analyst",
        model=ANALYST,
        system=WRITE_CASE + REVISE,
        prompt="\n".join(lines),
        shape=Case,
        max_tokens=CASE_TOKENS,
        effort="medium",
    )


def question_for_look(company: str, view: str, facts: Sequence[Item]) -> Question[Look]:
    lines = [f"Company: {company}", "", "<facts>"]
    lines += [f"- {safe(one.text)}" for one in facts]
    lines += ["</facts>", "", f"<sentence>\n{safe(view)}\n</sentence>", "", "Is it only a view?"]
    return Question(
        agent="fact checker",
        model=CHECKER,
        system=LOOK,
        prompt="\n".join(lines),
        shape=Look,
        max_tokens=LOOK_TOKENS,
        effort="medium",
    )
