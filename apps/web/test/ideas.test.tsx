// The idea cards, as the server writes them.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test, vi } from "vitest";
import { Card, IdeaList, IdeasPanel } from "../components/ideas";
import {
  type IdeaCard,
  type IdeaLine,
  type IdeaPanel,
  type IdeaRun,
  progress,
} from "../lib/ideas";

vi.mock("next/navigation", () => ({ useRouter: () => ({}), redirect: vi.fn() }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));

const fact: IdeaLine = {
  kind: "fact",
  text: "A new <b>shop</b> opens.",
  quotes: ["opens"],
  sources: [
    {
      kind: "announcement",
      name: "0000000001-26-000001 2",
      ticker: "AAA",
      number: "0000000001-26-000001",
      form: "8-K",
      filed_on: "2026-05-20",
      passage: 2,
      passage_kind: "text",
      text: "<script>alert(1)</script> A new shop opens.",
      url: "https://www.sec.gov/a.htm#p2",
    },
  ],
  note: "",
};
const price: IdeaLine = {
  kind: "statement",
  text: "One share cost USD 150.00.",
  quotes: [],
  sources: [],
  note: "",
};
const point = { facts: [fact], view: "That could help.", holds: null, answer: "" };
const idea: IdeaCard["idea"] = {
  id: 3,
  ticker: "AAPL",
  name: "Apple",
  outcome: "doubts",
  title: "Its shops keep <i>buyers</i>",
  frame: "long",
  made_at: "2026-06-10T10:00:00Z",
};
const card: IdeaCard = {
  idea,
  ends_on: "2029-06-10",
  event: null,
  event_on: null,
  price: { value: "150", currency: "USD", day: "2026-06-10", source: "Yahoo" },
  reason: [],
  case: [
    { ...point, holds: "weak", answer: "One supplier." },
    { ...point, facts: [price] },
  ],
  movers: [],
  against: [{ ...point, view: "It could cost more than it brings." }],
  why: "It rests on one supplier.",
  lost_a_point: true,
  revised: true,
  tests: [
    { words: "The closing price is below USD 120.00 by 2027-12-31.", by: "2027-12-31" },
  ],
  watch: ["The supplier leaves."],
  unseen: ["The conference call."],
  taken_out: [
    {
      part: "case",
      kind: "view",
      text: "Its rival is weaker.",
      finding: "adds",
      why: "It names a rival.",
      sources: [],
    },
  ],
  left_out: 1,
  withheld: 1,
  prompts: 1,
  answered_by: "an invented model",
  reader: "claude-haiku-5-5",
  analyst: "claude-sonnet-5-6",
  challenger: "claude-sonnet-5-6",
  checker: "claude-haiku-5-5",
  cost: "0.21",
};
const panel: IdeaPanel = {
  ticker: "AAPL",
  name: "Apple",
  why_not: null,
  one_run_limit: "0.50",
  run: null,
  ideas: [],
};
const run: IdeaRun = {
  state: "failed",
  why: "One side of the idea had no fact left.",
  goes_on: false,
  doing: "checking",
  steps_done: 2,
  steps: 9,
  started_at: "2026-06-10T09:00:00Z",
  cost: "0.05",
};
const html = (node: React.ReactNode) => renderToStaticMarkup(node);
const words = (node: React.ReactNode) =>
  html(node)
    .replace(/<[^>]+>/g, " ")
    .replaceAll("&#x27;", "'")
    .replaceAll("&quot;", '"')
    .replace(/\s+/g, " ");

test("the card shows both sides, the answers, and what would prove it wrong", () => {
  const shown = words(<Card card={card} />);
  for (const one of [
    "With doubts",
    "A point of the case had no fact left after the check.",
    "The challenger: It rests on one supplier.",
    "USD 150.00",
    "close of 10 Jun 2026, Yahoo",
    "Long: six months to three years",
    "Weak. One supplier.",
    "The challenger: no answer on this point that passed the checks.",
    "Source: our prices",
    "It could cost more than it brings.",
    "The levels are the floor's own judgement.",
    "The closing price is below USD 120.00 by 2027-12-31.",
    "only you can check The supplier leaves.",
    "The conference call.",
    "1 sentence was taken out",
    "It tells more than the facts beside it. The checker: It names a rival.",
    "revised the case once",
    "The check by code left out 1 sentence",
    "1 passage was not given to the models",
    "It cost $0.210000.",
  ])
    expect(shown).toContain(one);
});

test("what models and outsiders wrote is only text", () => {
  const shown = html(<Card card={card} />) + html(<IdeaList ideas={[idea]} />);
  expect(shown).not.toMatch(/<script|<b>|<i>/);
  expect(shown).toContain("announcement of 20 May 2026, 2</summary>");
  expect(shown).toContain('href="https://www.sec.gov/a.htm#p2"');
});

test("no idea shows its reason and no empty sides", () => {
  const none = { ...idea, outcome: "none" as const, title: "", frame: null };
  const shown = words(
    <Card
      card={{ ...card, idea: none, case: [], against: [], tests: [], reason: [point] }}
    />,
  );
  expect(shown).toContain("Why there is no idea");
  expect(shown).not.toContain("The case against");
  expect(shown).not.toContain("wrong if");
  expect(shown).not.toContain("revised");
});

test("the list keeps what was rejected", () => {
  const rejected = { ...idea, id: 4, outcome: "rejected" as const };
  const none = { ...idea, id: 5, outcome: "none" as const, title: "", frame: null };
  const shown = html(<IdeaList ideas={[none, rejected, idea]} />);
  for (const id of [3, 4, 5]) expect(shown).toContain(`href="/ideas/${id}"`);
  expect(words(<IdeaList ideas={[none, rejected]} />)).toMatch(
    /found no reason.*Rejected/,
  );
});

test("the button says what it costs, and why it is not there", () => {
  const shown = words(<IdeasPanel page={panel} />);
  expect(shown).toContain("Look for an idea");
  expect(shown).toContain("costs $0.50 at most");
  const not = html(<IdeasPanel page={{ ...panel, why_not: "The price is old." }} />);
  expect(not).toContain("The price is old.");
  expect(not).not.toContain("<button");
  const running: IdeaRun = { ...run, state: "running" };
  expect(html(<IdeasPanel page={{ ...panel, run: running }} />)).not.toContain("<button");
});

test("a look that failed says why, and goes on where it can", () => {
  const failed = words(<IdeasPanel page={{ ...panel, run }} />);
  expect(failed).toContain("gave no card. One side of the idea had no fact left.");
  expect(failed).not.toContain("Going on");
  const stopped: IdeaRun = { ...run, state: "interrupted", why: null, goes_on: true };
  const shown = words(<IdeasPanel page={{ ...panel, run: stopped }} failed />);
  expect(shown).toContain("was interrupted. The app stopped");
  expect(shown).toContain("Go on with the idea");
  expect(shown).toContain("It was not started.");
});

test("how far a look is", () => {
  expect(progress(run)).toBe("Checking the facts, 3 of 9");
  expect(progress({ ...run, doing: "challenging", steps: null })).toContain("against");
  expect(progress({ ...run, doing: null })).toBe("Starting");
});

test("a view that was taken out is not praised in silence", () => {
  const without = { ...point, view: "", holds: "holds" as const, answer: "It is fair." };
  const gone = "What it made of that did not pass the check and was taken out.";
  const judged = "The challenger had judged the point with it.";
  const shown = words(<Card card={{ ...card, case: [without], against: [] }} />);
  expect(shown).toContain(`${gone} ${judged} The challenger: Holds up. It is fair.`);
  // The case against is judged by nobody.
  const other = words(<Card card={{ ...card, case: [], against: [without] }} />);
  expect(other).toContain(gone);
  expect(other).not.toContain(judged);
});

test("a note of ours stands beside its sentence", () => {
  const noted = { ...price, note: "That year ended long before this price." };
  const shown = words(<Card card={{ ...card, case: [{ ...point, facts: [noted] }] }} />);
  expect(shown).toContain("Source: our prices That year ended long before this price.");
});
