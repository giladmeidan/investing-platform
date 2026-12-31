// The questions to the floor and their answers, as the server writes them.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test, vi } from "vitest";
import { Ask, type Pressed, pressedOf } from "../components/ask";
import { type AskPage, ending, progress, type Question } from "../lib/ask";
import { sourceName } from "../lib/file";

vi.mock("next/navigation", () => ({ useRouter: () => ({}), redirect: vi.fn() }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));

const question: Question = {
  id: "a1",
  question: "What about <b>China</b>?",
  asked_at: "2026-12-31T10:00:00Z",
  ended_at: "2026-12-31T10:01:00Z",
  state: "done",
  why: null,
  doing: "checking",
  steps_done: 3,
  steps: 4,
  outcome: "answered",
  advice: false,
  answer: [
    {
      ticker: "LAMP",
      name: "Northlight Lamps",
      sentences: [
        {
          text: "It applied in <i>China</i>.",
          side: "none",
          checked_by: "fact checker",
          quotes: ["applied"],
          sources: [
            {
              kind: "announcement",
              name: "0000000001-26-000777 4",
              ticker: "LAMP",
              number: "0000000001-26-000777",
              form: "8-K",
              filed_on: "2026-12-02",
              passage: 4,
              passage_kind: "text",
              text: "<script>alert(1)</script> We applied.",
              url: "https://www.sec.gov/a.htm#p4",
            },
          ],
        },
      ],
    },
  ],
  unseen: [],
  refused: [],
  searched: ["Northlight Lamps: its annual report"],
  withheld: 0,
  cost: "0.0312",
  prompts: 1,
  answered_by: "an invented model",
  reader: "claude-haiku-5-5",
  writer: "claude-sonnet-5-6",
  checker: "claude-haiku-5-5",
  hidden: false,
};
const page: AskPage = {
  why_not: null,
  highest: "0.15",
  question_characters: 500,
  running: false,
  questions: [question],
  hidden: 0,
  more: 0,
};
const html = (props: Partial<AskPage>, hidden = false, pressed?: Pressed) =>
  renderToStaticMarkup(
    <Ask page={{ ...page, ...props }} hidden={hidden} pressed={pressed} />,
  );
const words = (...props: Parameters<typeof html>) =>
  html(...props)
    .replace(/<[^>]+>/g, "")
    .replaceAll("&#x27;", "'")
    .replace(/\s+/g, " ");
const only = (change: Partial<Question>) => ({ questions: [{ ...question, ...change }] });

test("the highest cost stands beside the button, and all text is only text", () => {
  expect(words({})).toContain("It costs $0.15 at most");
  const shown = html({});
  expect(shown).toContain("What about &lt;b&gt;China&lt;/b&gt;?");
  expect(shown).toContain("It applied in &lt;i&gt;China&lt;/i&gt;.");
  expect(shown).toContain("&lt;script&gt;alert(1)&lt;/script&gt;");
  // React puts a script of its own beside a form.
  expect(shown).not.toContain("<script>alert");
});

test("the company stands above its sentences, also when it is the only one", () => {
  expect(html({})).toContain(">Northlight Lamps</h3>");
});

test("a sentence opens its announcement, here and in the original", () => {
  const shown = html({});
  expect(shown).toContain('href="/companies/LAMP/announcements/0000000001-26-000777"');
  expect(shown).toContain('href="https://www.sec.gov/a.htm#p4"');
  expect(words({})).toContain("Source: announcement of 2 Dec 2026, 4");
});

test("the line of a source says of when its report is", () => {
  const report = {
    kind: "passage" as const,
    name: "A2",
    which: "annual" as const,
    part: "risks" as const,
    number: 2,
    period_end: "2025-12-31",
    passage_kind: "text" as const,
    text: "The court has not decided.",
    url: "https://www.sec.gov/b.htm",
  };
  expect(sourceName(report)).toBe("annual report to 31 Dec 2025, 2");
  expect(sourceName({ ...report, period_end: null })).toBe("annual report 2");
});

test("what the floor cannot see is said before all else", () => {
  const shown = words(
    only({ outcome: "unseen", answer: [], unseen: ["News. No agent may read them."] }),
  );
  expect(shown).toContain("The floor cannot see that.");
  expect(shown).toContain("What the floor cannot see");
  expect(shown).toContain("News. No agent may read them.");
  expect(words(only({ outcome: "partly" }))).toContain("sees only a part of it");
});

test("whether to buy gets both sides, also when one is empty", () => {
  const answer = question.answer.map((about) => ({
    ...about,
    sentences: about.sentences.map((one) => ({ ...one, side: "for" as const })),
  }));
  const shown = words(only({ advice: true, answer }));
  expect(shown).toContain("The floor does not say what to do with a share.");
  expect(shown).toMatch(/What speaks for it.*It applied.*What speaks against it/);
  expect(shown).toContain("That does not mean there is nothing.");
  expect(ending({ ...question, advice: true, answer })).toBe("one side only");
});

test("what the checks took out is marked as such", () => {
  const refused: Question["refused"] = [
    {
      text: "It has 9 shops.",
      company: "Northlight Lamps",
      finding: "by_code",
      why: "A number does not stand in the passages.",
      quotes: [],
      sources: [],
    },
  ];
  expect(words(only({ outcome: "partly", refused }))).toContain(
    "1 sentence did not pass the checks, so something may be missing here.",
  );
  const shown = html(only({ outcome: "nothing_stood", answer: [], refused }));
  expect(shown).toContain("<s><bdi>It has 9 shops.</bdi></s>");
  expect(words(only({ outcome: "nothing_stood", answer: [], refused }))).toMatch(
    /no answer that stands.*1 sentence was taken out by the checks/,
  );
});

test("how it stands while it runs, and when it stopped", () => {
  const running = only({ state: "running", outcome: null, answer: [], steps: null });
  expect(words({ ...running, running: true })).toContain("Being answered. Step 4");
  expect(html({ ...running, running: true })).not.toContain("<textarea");
  expect(progress({ ...question, steps_done: 4 })).toBe(
    "Step 4 of 4, checking the facts",
  );
  expect(words(only({ state: "interrupted", outcome: null, answer: [] }))).toContain(
    "The app stopped in the middle of it. Ask again.",
  );
  const why = "This month's limit leaves no room for the call, so it was not made.";
  expect(words(only({ state: "failed", outcome: null, answer: [], why }))).toContain(
    `Not answered. ${why}`,
  );
});

test("when nothing can be asked, and what a press did not do", () => {
  const off = { why_not: "AI is off, because there is no key.", questions: [] };
  expect(html(off)).not.toContain("<textarea");
  expect(words(off)).toContain("Nothing can be asked now. AI is off");
  expect(words({}, false, "failed")).toContain("It was not asked. The app's API did not");
  expect(words({}, false, "busy")).toContain("Another question was being answered.");
  expect(pressedOf("long")).toBe("long");
  expect(pressedOf("<b>")).toBeUndefined();
});

test("older and hidden ones", () => {
  const older = { ...question, id: "a2", question: "Older?", outcome: "unseen" as const };
  const shown = words({ questions: [question, older], hidden: 2, more: 1 });
  expect(shown).toMatch(/Earlier questions.*Older\?.*the floor cannot see that/);
  expect(shown).toContain("1 older one is kept, and not shown.");
  expect(shown).toContain("2 hidden questions");
  const hidden = html(only({ hidden: true }), true);
  expect(hidden).toContain("Show again");
  expect(hidden).not.toContain("<textarea");
});
