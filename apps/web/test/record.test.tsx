// The record of ideas, as the server writes it.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test, vi } from "vitest";
import { failureOf, Ideas, Record } from "../components/record";
import type { IdeaRow } from "../lib/ideas";
import {
  againstIndex,
  type End,
  type IdeaRecord,
  type RecordPage,
  type RecordRow,
  type Result,
  resultWords,
  type Tally,
  tallyWords,
} from "../lib/record";

vi.mock("next/navigation", () => ({ useRouter: () => ({}), redirect: vi.fn() }));
vi.mock("next/cache", () => ({ revalidatePath: vi.fn() }));

const idea: IdeaRow = {
  id: 3,
  ticker: "AAPL",
  name: "Apple",
  outcome: "stands",
  title: "Its shops keep <i>buyers</i>",
  frame: "long",
  made_at: "2026-06-10T10:00:00Z",
};
const result: Result = {
  why: null,
  change: 0.152,
  until: "2026-06-30",
  old: false,
  times: null,
  index: "S&P 500",
  index_change: -0.031,
  final: false,
};
const end: End = {
  how: "wrong_if",
  day: "2026-06-18",
  decided: "closing price USD 89.00 on 18 June 2026, Yahoo",
  url: null,
  reason: "",
  noted: true,
};
const row: RecordRow = { idea, end: null, result, you_check: false, opinion: null };
const tally: Tally = {
  logged: 4,
  open: 2,
  ended: 2,
  how: { wrong_if: 1, you: 1 },
  with_result: 1,
  above_index: 1,
  too_early: true,
};
const nobody: Tally = { ...tally, logged: 0, open: 0, ended: 0, how: {} };
const record: IdeaRecord = {
  row,
  tests: ["waiting"],
  checked_at: null,
  happened: null,
  feedback: [],
  note_characters: 1000,
};
const html = (node: React.ReactNode) => renderToStaticMarkup(node);
const words = (node: React.ReactNode) =>
  html(node)
    .replace(/<[^>]+>/g, " ")
    .replaceAll("&#x27;", "'")
    .replaceAll("&amp;", "&")
    .replace(/\s+/g, " ");

test("the share stands beside its index, with the day", () => {
  expect(resultWords(result)).toBe(
    "Share +15.2%, S&P 500 \u22123.1%, to the close of 30 Jun 2026",
  );
  expect(resultWords({ ...result, index_change: null })).toContain(
    "the S&P 500 is not known up to that day",
  );
  const none = { ...result, change: null, until: null };
  expect(resultWords({ ...none, why: "not_comparable" })).toMatch(/^No number: today's/);
  expect(resultWords({ ...none, why: "no_close_yet" })).toMatch(/^No number yet/);
});

test("a few ended ideas prove nothing, and it says so", () => {
  expect(tallyWords(tally)).toBe("4 logged: 2 open, 1 proved wrong, 1 that you ended.");
  expect(againstIndex(tally, 20)).toBe(
    "Too early to judge: 2 ended, and under 20 it is mostly luck. " +
      "1 of 1 did better than the index. For 1 of the ended ones there is no comparison.",
  );
  expect(againstIndex({ ...tally, too_early: false, with_result: 2 }, 2)).toBe(
    "1 of 2 did better than the index.",
  );
  expect(againstIndex(nobody, 20)).toBe("Too early to judge: none has ended.");
});

test("the list has open, ended and rejected ideas, and no word of a model is code", () => {
  const page: RecordPage = {
    summary: {
      kept: tally,
      rejected: nobody,
      least_ended: 20,
      opinions: { useful: 2 },
      reasons: {},
    },
    rows: [
      { ...row, you_check: true, opinion: "useful" },
      { ...row, idea: { ...idea, id: 2 }, end, result: { ...result, final: true } },
      {
        ...row,
        idea: { ...idea, id: 1, outcome: "rejected" },
        result: { ...result, old: true },
      },
    ],
    none: [{ ...idea, id: 4, outcome: "none", title: "", frame: null }],
  };
  const shown = words(<Ideas page={page} />);
  expect(shown).toMatch(/In numbers.* Open 1 .* Ended 1 .* Rejected 1 .* No idea 1 /);
  for (const one of [
    "Time for you to check what the app cannot.",
    "Proved wrong on 18 Jun 2026: closing price USD 89.00 on 18 June 2026, Yahoo.",
    "You: Useful",
    "2 useful.",
    "30 Jun 2026 old",
    "Dividends are not counted",
    "found no reason to buy",
  ])
    expect(shown).toContain(one);
  expect(shown).not.toContain("Rejected by the challenger");
  expect(html(<Ideas page={page} />)).not.toContain("<i>");
});

test("an open idea can be judged and ended", () => {
  const shown = words(<Record record={record} watch={["The supplier leaves."]} />);
  expect(shown).toContain("It is open.");
  expect(shown).toContain("never goes to an AI");
  expect(shown).toContain("End this idea yourself");
  expect(shown).not.toContain("You check");
  expect(shown).not.toContain("not stored");
  const split = { ...record, row: { ...row, result: { ...result, times: 10 } } };
  expect(words(<Record record={split} watch={[]} />)).toContain("counts as 10 today");
});

test("an ended idea shows why, keeps older feedback, and cannot end again", () => {
  const said = { reason: null, made_at: "2026-07-01T10:00:00Z" } as const;
  const ended: IdeaRecord = {
    ...record,
    row: { ...row, end: { ...end, how: "you", decided: "", reason: "<b>Enough</b>" } },
    checked_at: "2026-07-02T10:00:00Z",
    happened: false,
    feedback: [
      { ...said, opinion: "not_useful", reason: "too_risky", note: "" },
      { ...said, opinion: "useful", note: "A <b>note</b>" },
    ],
  };
  const shown = words(<Record record={ended} watch={["It leaves."]} failed="feedback" />);
  expect(shown).toContain("You ended it on 18 Jun 2026.");
  expect(shown).toContain("none of these happened");
  expect(shown).toMatch(/What you said before .*: Useful/);
  expect(shown).toContain("It was not stored.");
  expect(shown).not.toContain("End this idea yourself");
  expect(html(<Record record={ended} watch={[]} />)).not.toContain("<b>");
  const seen = { ...ended, row: { ...ended.row, end: { ...end, noted: false } } };
  expect(words(<Record record={seen} watch={[]} />)).toContain("next daily run records");
});

test("only what the page knows can have failed", () => {
  expect(failureOf("end")).toBe("end");
  expect(failureOf(["end"])).toBeUndefined();
  expect(failureOf("<script>")).toBeUndefined();
});
