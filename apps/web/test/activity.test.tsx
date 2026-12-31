// The Floor activity screen, as the server writes it.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { Activity } from "../components/activity";
import { callCost, dollars, monthOf, spentOf } from "../lib/spending";

type Data = Parameters<typeof Activity>[0]["activity"];
type RunCalls = Data["runs"][number];
type Call = RunCalls["calls"][number];

const call: Call = {
  id: 1,
  asked_at: "2026-12-30T12:00:00Z",
  purpose: "test",
  agent: "ai-check",
  source: "Anthropic",
  model: "claude-haiku-5-5",
  state: "answered",
  cost: "0.0000520000",
  highest: false,
  input_tokens: 1200,
  output_tokens: 34,
  why: null,
};
const runOf = (one: Call): RunCalls => ({
  run_id: `r${one.id}`,
  purpose: one.purpose,
  first_at: one.asked_at,
  last_at: one.asked_at,
  cost: one.cost,
  highest: one.highest,
  calls: [one],
});
const shown = (activity: Partial<Data>) =>
  renderToStaticMarkup(
    <Activity
      activity={{
        off: null,
        month: "2026-12-01T00:00:00Z",
        budgets: [
          { purpose: "run", spent: "0", limit: "7" },
          { purpose: "test", spent: "0.000052", limit: "3" },
        ],
        one_run_limit: "0.50",
        runs: [],
        runs_in_all: 0,
        ...activity,
      }}
      files={[{ run_id: "r2", ticker: "KO", kind: "file" }]}
    />,
  ).replace(/<[^>]+>/g, "");

test("small sums are never shown as nothing", () => {
  expect(["0", "0.0000001", "0.004", "0.01", "6.999", "7"].map(dollars)).toEqual([
    "$0.00",
    "under $0.01",
    "under $0.01",
    "$0.01",
    "$7.00",
    "$7.00",
  ]);
  expect(["0", "0.0000001", "0.0000520000", "0.49"].map(callCost)).toEqual([
    "$0",
    "under $0.000001",
    "$0.000052",
    "$0.490000",
  ]);
});

test("a month that is nearly used up does not look used up", () => {
  expect(spentOf("6.9960000000", "7")).toBe("$6.996000");
  expect(spentOf("6.99", "7")).toBe("$6.99");
  expect(spentOf("7.0000000000", "7")).toBe("$7.00");
});

test("the month ends in UTC, also in December", () => {
  expect(monthOf("2026-12-01T00:00:00Z")).toEqual({
    name: "December 2026",
    next: "1 January",
  });
});

test("AI that is off says why and how to turn it on; AI that is on does not", () => {
  const off = shown({ off: "AI is off, because there is no key." });
  expect(off).toContain("AI is off, because there is no key. Everything else works");
  expect(off).toContain("FLOOR_ANTHROPIC_API_KEY=&lt;your key&gt;");
  expect(shown({})).not.toContain("FLOOR_ANTHROPIC_API_KEY");
  expect(shown({})).toContain("No call was made yet.");
});

test("a limit of 0 and a used up month say why no call is made", () => {
  const budgets: Data["budgets"] = [
    { purpose: "run", spent: "7.0000", limit: "7" },
    { purpose: "test", spent: "0", limit: "0" },
  ];
  const page = shown({ budgets });
  expect(page).toContain("Used up. No call is made before 1 January.");
  expect(page).toContain("The limit is 0, so no call is made.");
  expect(shown({})).not.toMatch(/Used up|limit is 0/);
});

test("each call shows its cost, and whether that is the real one", () => {
  const answered = shown({ runs: [runOf(call)], runs_in_all: 80 });
  expect(answered).toContain("of the last 1 runs of 80");
  expect(answered).toContain("Answered1,200 in34 out$0.000052");
  expect(answered).not.toContain("the most it can be");

  const why = "The answer did not arrive. The call may have been paid for.";
  const unknown = shown({
    runs: [
      runOf({
        ...call,
        state: "unknown",
        highest: true,
        input_tokens: null,
        output_tokens: null,
        why,
      }),
    ],
  });
  expect(unknown).toContain(`Not known${why}not known`);
  expect(unknown).toContain("the most it can be, and counted so");
  expect(unknown).toContain("1 call, $0.000052 at most, 1 without a usable answer");
});

test("the calls for a file stand under the company's name", () => {
  const page = shown({ runs: [runOf({ ...call, id: 2, purpose: "run" }), runOf(call)] });
  expect(page).toContain("Company file of KO");
  expect(page).toContain("Testing: ai-check");
});
