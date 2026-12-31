// The words for the record of ideas.
import type { components } from "./api-types";
import { day, percent } from "./figures";

type Schemas = components["schemas"];
export type RecordPage = Schemas["RecordPage"];
export type RecordRow = Schemas["RecordRow"];
export type IdeaRecord = Schemas["IdeaRecord"];
export type Result = Schemas["Result"];
export type End = Schemas["End"];
export type Tally = Schemas["Tally"];
export type Feedback = Schemas["Feedback"];
export type Opinion = Feedback["opinion"];
export type Reason = NonNullable<Feedback["reason"]>;

export const OPINION: Record<Opinion, string> = {
  useful: "Useful",
  not_useful: "Not useful",
  knew_it: "Already knew it",
};

export const REASON: Record<Reason, string> = {
  new_to_me: "It showed me something new",
  both_sides: "Both sides were clear",
  good_timing: "It came at a good time",
  weak_case: "The case was weak",
  too_risky: "Too risky for me",
  wrong_time_frame: "The time frame does not suit me",
  not_my_kind: "Not my kind of company",
};

export const HOW: Record<End["how"], string> = {
  wrong_if: "Proved wrong",
  time_up: "Time was up",
  you_saw: "You saw it go wrong",
  you: "You ended it",
};

const COUNTED: Record<End["how"], string> = {
  wrong_if: "proved wrong",
  time_up: "with their time up",
  you_saw: "that you saw go wrong",
  you: "that you ended",
};

export const TEST: Record<NonNullable<IdeaRecord["tests"][number]>, string> = {
  met: "This happened.",
  waiting: "Not so far.",
  held: "Its day has passed, and it did not happen.",
  unknown: "Its day has passed, and the app has no price or report to say.",
};

const NONE: Record<NonNullable<Result["why"]>, string> = {
  no_prices: "No number: there are no prices of this share.",
  not_comparable:
    "No number: today's prices do not fit the logged one, so the change would be a guess.",
  no_close_yet: "No number yet: the close of the day it ended is not known.",
  no_new_close: "No number yet: there was no close after the logged one.",
  ended_at_once: "No number: it ended before there was a new close.",
};

/** The share and its index in the same days, in one sentence. */
export function resultWords(result: Result): string {
  if (result.why !== null || result.change === null || result.until === null) {
    return NONE[result.why ?? "no_prices"];
  }
  const share = `Share ${percent(result.change, true)}`;
  const index =
    result.index_change === null
      ? `the ${result.index} is not known up to that day`
      : `${result.index} ${percent(result.index_change, true)}`;
  return `${share}, ${index}, to the close of ${day(result.until)}`;
}

export const WAITS =
  "Its time is up, but the price or the reports of its last day are not known yet, so it has not ended.";

/** "4 logged: 2 open, 1 proved wrong, 1 that you ended." */
export function tallyWords(tally: Tally): string {
  const how = (Object.keys(COUNTED) as End["how"][])
    .filter((one) => tally.how[one])
    .map((one) => `${tally.how[one]} ${COUNTED[one]}`);
  return `${tally.logged} logged: ${[`${tally.open} open`, ...how].join(", ")}.`;
}

/** Only of ideas that ended, because the others can still turn. */
export function againstIndex(tally: Tally, least: number): string {
  if (tally.ended === 0) return "Too early to judge: none has ended.";
  const early = tally.too_early
    ? `Too early to judge: ${tally.ended} ended, and under ${least} it is mostly luck.`
    : "";
  const without = tally.ended - tally.with_result;
  const beside =
    tally.with_result > 0
      ? `${tally.above_index} of ${tally.with_result} did better than the index.`
      : "";
  const missing =
    without > 0 ? `For ${without} of the ended ones there is no comparison.` : "";
  return [early, beside, missing].filter(Boolean).join(" ");
}

/** One share of the logged day is so many now. */
export function splitWords(times: number): string {
  const number = new Intl.NumberFormat("en-US", { maximumFractionDigits: 4 });
  return `One share of that day counts as ${number.format(times)} today, because of a split or something like it. The change takes that into account.`;
}
