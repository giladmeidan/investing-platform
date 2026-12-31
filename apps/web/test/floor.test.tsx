// The runs on the Floor activity screen, as the server writes them.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { Floor } from "../components/floor";
import { broughtBy, byCompany, madeUp, took } from "../lib/floor";
import type { FloorPage, Run, Step } from "../lib/floor";

const step: Step = {
  ticker: "KO",
  what: "reports",
  state: "done",
  said: "no new one",
  started_at: "2026-12-31T08:12:00Z",
  ended_at: "2026-12-31T08:12:02Z",
  cost: "0",
};
const run: Run = {
  id: 1,
  kind: "daily",
  state: "done",
  due_at: "2026-12-31T04:00:00Z",
  missed: 2,
  started_at: "2026-12-31T08:12:00Z",
  ended_at: "2026-12-31T08:15:00Z",
  cost: "0",
  new_reports: [],
  announced: [],
  written: [],
  looked_for: [],
  failed: 0,
  put_off: 0,
  steps: [step],
};
const floor: FloorPage = {
  automatic: true,
  hour_utc: 4,
  next_at: "2027-01-01T04:00:00Z",
  due_now: false,
  offer: {
    tickers: [],
    highest: "0",
    one_file: "0.50",
    tries: 3,
    left: "6.5",
    why_not: null,
  },
  waits: null,
  runs: [],
  files: [],
};
// The clock of `Retry` needs the app's router, so nothing here is under way.
const shown = (some: Partial<FloorPage>, pressed?: "failed" | "changed") =>
  renderToStaticMarkup(<Floor floor={{ ...floor, ...some }} pressed={pressed} />)
    .replace(/<[^>]+>/g, "")
    .replaceAll("&#x27;", "'");

test("the switch says what is next, or that nothing runs", () => {
  expect(shown({})).toContain("Next run: 1 Jan 2027, 04:00 UTC");
  expect(shown({})).toContain("Each day at 04:00 UTC");
  expect(shown({})).toContain("Nothing ran yet.");
  expect(shown({ automatic: false, next_at: null })).toContain("Nothing runs by itself.");
});

test("a run that was late says for what it made up", () => {
  const page = shown({ runs: [run] });
  expect(page).toContain("Daily run, 31 Dec 2026, 08:12 UTC");
  expect(page).toContain("done, 3 min, $0");
  expect(page).toContain(
    "It was due 31 Dec 2026, 04:00 UTC. The 2 days before had no run",
  );
  expect(page).toContain("KOReports: no new one2 s$0");
  expect(madeUp(0)).toBe("");
});

test("the highest cost stands beside the button, and what is left", () => {
  const offer = { ...floor.offer, tickers: ["AAPL", "KO"], highest: "1.00" };
  const page = shown({ offer });
  expect(page).toContain("2 companies have no file, or a newer report");
  expect(page).toContain("It costs $1.00 at most, $0.50 for each");
  expect(page).toContain("3 times in all, for $0.50 at most each time");
  expect(page).toContain("this month's limit, $6.50");
  expect(shown({})).not.toContain("Write the files");
  const none = shown({ offer: { ...offer, why_not: "AI is off." } });
  expect(none).toContain("AI is off.");
  expect(none).not.toContain("Write the files");
});

test("files that wait say why and until when", () => {
  const offer = { ...floor.offer, tickers: ["KO"], why_not: "It is used up." };
  const waits = { tickers: ["KO"], why: "No room.", until: "2027-01-01T04:00:00Z" };
  expect(shown({ offer, waits })).toContain(
    "Writing waits until 1 Jan 2027, 04:00 UTC. No room. That was for KO. Reading goes on.",
  );
  expect(shown({ offer, waits, automatic: false })).toContain(
    "Automatic runs are off, so nothing writes them by itself then.",
  );
  expect(shown({ offer, waits: { ...waits, until: null } })).toContain("Writing waits.");
});

test("a press that did nothing says so", () => {
  expect(shown({}, "failed")).toContain("Nothing was changed. The app's API did not");
  expect(shown({}, "changed")).toContain("Nothing was changed. What you pressed was not");
});

test("steps stand by company, and a run in one sentence", () => {
  const dollar: Step = { ...step, ticker: null, what: "dollar" };
  const rows = byCompany([
    dollar,
    step,
    { ...step, ticker: "T" },
    { ...step, what: "file" },
  ]);
  expect(rows.map((row) => [row.ticker, row.steps.length])).toEqual([
    [null, 1],
    ["KO", 2],
    ["T", 1],
  ]);
  expect(broughtBy(run)).toBe("Nothing new.");
  expect(broughtBy({ ...run, state: "running" })).toBe("");
  expect(broughtBy({ ...run, put_off: 2 })).toBe("2 files wait.");
  expect(broughtBy({ ...run, new_reports: ["KO"], written: ["KO"], failed: 2 })).toBe(
    "New reports: KO. Files written: KO. 2 steps failed.",
  );
  expect(broughtBy({ ...run, announced: ["KO"] })).toBe("New announcements: KO.");
});

test("the time of steps is added up, and never shown while one is under way", () => {
  const open = { ...step, ended_at: null };
  // The app was off for days before the next run took over.
  expect(took([step, { ...step, state: "dropped" }])).toBe("2 s");
  expect(took([{ ...run, state: "overtaken" }])).toBe("");
  expect(took([step, step])).toBe("4 s");
  expect(took([step, open])).toBe("");
  expect(took([{ ...step, started_at: null, ended_at: null }])).toBe("");
  // A clock that was set back.
  expect(took([{ ...step, started_at: step.ended_at, ended_at: step.started_at }])).toBe(
    "under 1 s",
  );
  expect(took([{ ...step, ended_at: "2026-12-31T10:17:00Z" }])).toBe("2 h 5 min");
});
