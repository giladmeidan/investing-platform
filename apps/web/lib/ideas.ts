// The words for ideas on the screen.
import type { components } from "./api-types";
import { FINDING as CHECKED } from "./file";

type Schemas = components["schemas"];
export type IdeaPanel = Schemas["IdeaPanel"];
export type IdeaCard = Schemas["IdeaCard"];
export type IdeaRow = Schemas["IdeaRow"];
export type IdeaRun = Schemas["IdeaRunState"];
export type IdeaPoint = Schemas["IdeaPoint"];
export type IdeaLine = Schemas["IdeaLine"];
export type TakenOut = Schemas["TakenOut"];

export const OUTCOME: Record<IdeaRow["outcome"], string> = {
  stands: "Stands",
  doubts: "With doubts",
  rejected: "Rejected",
  none: "No idea",
};

/** What the outcome means, for someone who sees a card for the first time. */
export const MEANS: Record<IdeaRow["outcome"], string> = {
  stands: "The challenger tried to break it and let it stand.",
  doubts: "The challenger still has serious doubts, so it is shown with them.",
  rejected: "The challenger found a flaw that breaks it. It is kept as a record.",
  none: "The analyst looked and found no honest reason to buy now.",
};

export const FRAME: Record<NonNullable<IdeaRow["frame"]>, string> = {
  short: "Short: up to three months",
  long: "Long: six months to three years",
};

export const HOLDS: Record<NonNullable<IdeaPoint["holds"]>, string> = {
  holds: "Holds up",
  weak: "Weak",
  fails: "Fails",
};

export const PART: Record<TakenOut["part"], string> = {
  reason: "why there is no idea",
  title: "title",
  event: "event",
  case: "case for",
  movers: "what could move the price",
  watch: "what you check",
  against: "case against",
  answers: "the challenger's answer",
  verdict: "the challenger's reason",
};

export const FINDING: Record<TakenOut["finding"], string> = {
  ...CHECKED,
  adds: "It tells more than the facts beside it",
  no_fact: "The facts it speaks of did not stand",
  number: "A number in a sentence that may hold none",
  banned: "A promise, a price to expect or an order",
  no_source: "No source",
  no_such_source: "Its source does not exist",
  odd_text: "Not usable as text",
};

const DOING: Record<NonNullable<IdeaRun["doing"]>, string> = {
  reading: "Reading the announcements",
  writing: "The analyst is writing the case",
  challenging: "The challenger is writing the case against",
  judging: "The challenger is judging the case",
  revising: "The analyst is revising it once",
  checking: "Checking the facts",
};

export function progress(run: IdeaRun): string {
  if (run.doing === null) return "Starting";
  if (run.steps === null || run.doing !== "checking") return DOING[run.doing];
  const now = Math.min(run.steps_done + 1, run.steps);
  return `${DOING[run.doing]}, ${now} of ${run.steps}`;
}
