// The words for what the floor looks for by itself.
import type { components } from "./api-types";

type Schemas = components["schemas"];
export type ScoutPage = Schemas["ScoutPage"];
export type ShownLook = Schemas["ShownLook"];
export type SeenCompany = Schemas["SeenCompany"];

/** What came of a look, in one sentence. */
export function cameOf(look: ShownLook): string {
  const of = (state: SeenCompany["state"]) =>
    look.companies.filter((one) => one.state === state).map((one) => one.ticker);
  switch (look.outcome) {
    case "quiet":
      return "Nothing new at any company, so no AI was asked.";
    case "unread":
      return "Nothing new at the companies that could be read, so no AI was asked.";
    case "nobody":
      return "Something was new, but at no company that could be worked out, so no AI was asked.";
    case "none":
      return "Nothing was worth working out.";
    case "chosen":
      return `Chosen: ${of("chosen").join(", ")}.`;
  }
}

/** The companies that say only one thing: "Nothing new: KO, TSEM. An idea is open: AAPL." */
export function others(companies: SeenCompany[]): string {
  const groups = [
    ["open_idea", "An idea is open already"],
    ["nothing_new", "Nothing new"],
  ] as const;
  return groups
    .map(([state, words]) => {
      const names = companies.filter((one) => one.state === state && !one.why);
      return names.length > 0
        ? `${words}: ${names.map((one) => one.ticker).join(", ")}.`
        : "";
    })
    .filter(Boolean)
    .join(" ");
}
