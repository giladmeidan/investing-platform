// The words for a report's text on the screen.
import type { components } from "./api-types";

type Schemas = components["schemas"];
export type TextState = Schemas["TextState"];
export type TextPage = Schemas["TextPage"];
export type Part = Schemas["ShownPart"];
export type Passage = Schemas["ShownPassage"];

export const REPORT: Record<TextState["which"], string> = {
  annual: "Annual report",
  quarterly: "Quarterly report",
};

export const PART: Record<Part["name"], string> = {
  business: "Business",
  risks: "Risks",
  management: "Management's discussion",
};

export const FAILED: Record<
  NonNullable<NonNullable<TextState["last_try"]>["problem"]>,
  string
> = {
  no_contact: "The SEC asks who is reading, and SEC_CONTACT in the file .env is empty.",
  unreachable: "The SEC did not answer in time. Refresh tries again.",
  refused: "The SEC refused the request. Wait a while before trying again.",
  unknown_company: "The SEC does not know this company.",
  odd: "The SEC's page of it could not be used, so nothing of it was kept.",
};
