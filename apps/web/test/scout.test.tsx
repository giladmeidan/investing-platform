// What the floor looks for by itself, as the server writes it.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { Scout } from "../components/scout";
import { cameOf, others } from "../lib/scout";
import type { ScoutPage, SeenCompany, ShownLook } from "../lib/scout";

const company: SeenCompany = {
  ticker: "LAMP",
  name: "Northlight Lamps",
  state: "chosen",
  why: "A contract like this could change what the company is worth.",
  facts: [
    { text: "It won a contract.", new: true, named: true, url: "https://www.sec.gov/1" },
    { text: "Its price did not move.", new: false, named: false, url: null },
  ],
  idea: {
    id: 7,
    ticker: "LAMP",
    name: "Northlight Lamps",
    made_at: "2027-01-02T04:10:00Z",
    outcome: "stands",
    frame: "long",
    title: "A title",
  },
  said: "",
};
const look: ShownLook = {
  id: 1,
  kind: "weekly",
  since: "2026-12-26T04:05:00Z",
  made_at: "2027-01-02T04:05:00Z",
  outcome: "chosen",
  refused: 0,
  answered_by: "Anthropic",
  scout: "claude-sonnet-5-6",
  cost: "0.0181",
  companies: [company],
};
const scout: ScoutPage = {
  on: true,
  a_week: 2,
  this_week: 1,
  limit: "5",
  spent: "1.2",
  one_idea: "0.50",
  stopped: false,
  looks: [look],
};
const shown = (some: Partial<ScoutPage>, automatic = true) =>
  renderToStaticMarkup(<Scout scout={{ ...scout, ...some }} automatic={automatic} />)
    .replace(/<[^>]+>/g, "")
    .replaceAll("&#x27;", "'");
const of = (some: Partial<SeenCompany>) => ({
  looks: [{ ...look, companies: [{ ...company, ...some }] }],
});

test("a choice stands with its reason, its facts and what came of it", () => {
  const page = shown({});
  expect(page).toContain("1 of 2 chosen this week.");
  expect(page).toContain("Weekly look, 2 Jan 2027, 04:05 UTC$0.018100Chosen: LAMP.");
  expect(page).toContain("LAMP Northlight LampsStandsA contract like this could");
  expect(page).toContain("It won a contract. Open it at the SECOpen what came of it");
  expect(page).toContain("What else was in its listIts price did not move.");
  expect(page).not.toContain("has stopped");
  expect(renderToStaticMarkup(<Scout scout={scout} automatic />)).toContain(
    'href="/ideas/7"',
  );
});

test("without words that stand, the facts say why, and a choice says how it stands", () => {
  const page = shown(of({ why: "", idea: null, said: "Not worked out yet." }));
  expect(page).toContain(
    "Its reason in words did not stand the check. It rests on:It won",
  );
  expect(page).toContain("Not worked out yet.");
});

test("at its limit it says that it stopped, and what goes on", () => {
  const page = shown({ stopped: true, spent: "4.61" });
  expect(page).toContain(
    "The search has stopped for this month. It ends at $5.00. $4.61",
  );
  expect(page).toContain(
    "up to $0.50. Company files, Ask and ideas that you ask for go on",
  );
});

test("off says so, and so does a floor that never looked", () => {
  expect(shown({}, false)).toContain("Automatic runs are off, so it does not look");
  expect(shown({ on: false })).toContain("It is turned off in the settings.");
  expect(shown({ looks: [] })).toContain("It has not looked yet.");
});

test("what was passed over, and what could not be worked out", () => {
  const passed = shown(of({ state: "passed_over", why: "", idea: null }));
  expect(passed).toContain("Passed overLAMP Northlight LampsIt won a contract.");
  const not = shown(of({ state: "not_now", why: "It has no company file yet." }));
  const open = shown(of({ state: "open_idea", why: "An idea is open. But its price." }));
  expect(open).toContain("Not possible nowLAMP Northlight Lamps: An idea is open. But");
  expect(open).not.toContain("An idea is open already");
  expect(not).toContain("Not possible nowLAMP Northlight Lamps: It has no");
});

test("what came of a look, in one sentence", () => {
  const came = (outcome: ShownLook["outcome"]) => cameOf({ ...look, outcome });
  expect(came("quiet")).toBe("Nothing new at any company, so no AI was asked.");
  expect(came("unread")).toContain("at the companies that could be read");
  expect(came("nobody")).toContain("at no company that could be worked out");
  expect(came("none")).toBe("Nothing was worth working out.");
  expect(others([company])).toBe("");
  expect(
    others([
      { ...company, why: "", state: "nothing_new" },
      { ...company, why: "", ticker: "PUMP", state: "open_idea" },
    ]),
  ).toBe("An idea is open already: PUMP. Nothing new: LAMP.");
});

test("what code threw away is counted", () => {
  const page = shown({ looks: [{ ...look, refused: 1 }] });
  expect(page).toContain("Code threw away 1 choice: too many, or resting on facts");
});
