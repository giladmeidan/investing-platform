// The words for the daily note on the Today screen. Every number comes from the API.
import type { components } from "./api-types";
import { day, percent } from "./figures";
import { money } from "./prices";

type Schemas = components["schemas"];
export type TodayPage = Schemas["TodayPage"];
export type Note = Schemas["ShownNote"];
export type Close = Schemas["Close"];
export type NoteText = Schemas["NoteText"];

/** An index has points and no currency. The dollar is worth so many shekels. */
export function closeValue({ value, currency, name }: Close): string {
  if (value === null) return "";
  if (name === "US dollar") return `ILS ${Number(value).toFixed(4)}`;
  if (currency) return money(value, currency);
  return new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Number(value));
}

/** The change, or why there is none. */
export function changeOf({ state, change, name, since, day: of }: Close): string {
  const what = name === "US dollar" ? "rate" : "close";
  if (state === "missing") return `${what} not read`;
  if (state === "same") return of ? `no new ${what}` : `no ${what} yet`;
  if (change === null || since === null) return "nothing to compare it with yet";
  return `${percent(change, true)} since ${day(since)}`;
}

/** The time that the note covers. */
export const covers = ({ day: until, since }: Note) =>
  `What came after ${day(since)}, up to the close of ${day(until)}.`;

/** Why there is no text on top, or none that stood. */
export function whyNoText(note: Note): string {
  if (note.state === "failed") {
    return `The editor's text is missing. ${note.why ?? ""} The list below is complete without it.`;
  }
  if (note.state === "written") {
    return note.refused.length + note.left_out > 0
      ? "Nothing that the editor wrote passed the checks. The list below holds everything."
      : "The editor found only routine in it. The list below holds everything.";
  }
  if (note.reports.length + note.announcements.length === 0) {
    return note.unread.length > 0
      ? "Nothing new was found, but not every company could be read. See below."
      : "No company on your list filed a report or an announcement with the SEC.";
  }
  return "There was no text to read in what is new, so the editor wrote nothing.";
}

/** Who wrote, in one sentence, when no text stands with its models. */
export function whoWrote({ state }: Note): string {
  if (state === "quiet") return "No AI was asked for it.";
  if (state === "writing") return "AI is writing the text on top.";
  return "AI was to write a text on top, and did not finish it.";
}
