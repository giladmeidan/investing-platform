// The words for the runs on the Floor activity screen.
import type { components } from "./api-types";

type Schemas = components["schemas"];
export type FloorPage = Schemas["FloorPage"];
export type Run = Schemas["ShownRun"];
export type Step = Schemas["ShownStep"];

export const KIND: Record<Run["kind"], string> = {
  daily: "Daily run",
  files: "Files you asked for",
};

export const STATE: Record<Run["state"], string> = {
  waiting: "waits for the run before it",
  running: "under way",
  interrupted: "interrupted, and goes on in a moment",
  done: "done",
  switched_off: "ended early, because automatic runs were turned off",
  overtaken: "interrupted, and the next daily run took over",
};

export const WHAT: Record<Step["what"], string> = {
  dollar: "Dollar in shekels",
  indexes: "S&P 500 and TA-125",
  reports: "Reports",
  announcements: "Announcements",
  prices: "Prices",
  news: "News",
  record: "Ideas",
  file: "Company file",
  scout: "The floor's search for ideas",
  idea: "Look for an idea",
};

/** The steps of one company together, in the order of the run. The dollar rate, the
 * indexes and the ideas have no company. */
export function byCompany(steps: Step[]): { ticker: string | null; steps: Step[] }[] {
  const rows = new Map<string | null, Step[]>();
  for (const step of steps)
    rows.set(step.ticker, [...(rows.get(step.ticker) ?? []), step]);
  return [...rows].map(([ticker, own]) => ({ ticker, steps: own }));
}

/** What a run brought: "New reports: KO. Files written: KO. 1 step failed." */
export function broughtBy(run: Run): string {
  const { new_reports: reports, announced, written, failed, put_off: putOff } = run;
  const looked = run.looked_for;
  const parts = [
    ...(reports.length > 0 ? [`New reports: ${reports.join(", ")}.`] : []),
    ...(announced.length > 0 ? [`New announcements: ${announced.join(", ")}.`] : []),
    ...(written.length > 0 ? [`Files written: ${written.join(", ")}.`] : []),
    ...(looked.length > 0 ? [`An idea looked for: ${looked.join(", ")}.`] : []),
    ...(failed > 0 ? [failed === 1 ? "1 step failed." : `${failed} steps failed.`] : []),
    ...(putOff > 0 ? [putOff === 1 ? "1 file waits." : `${putOff} files wait.`] : []),
  ];
  if (parts.length > 0) return parts.join(" ");
  return run.state === "done" ? "Nothing new." : "";
}

/** The time that steps took, added up. Empty while one is under way or none began. One that was
 * dropped says nothing: the app may have been off for most of the time. */
export function took(
  steps: { state: string; started_at: string | null; ended_at: string | null }[],
): string {
  let seconds = 0;
  let any = false;
  for (const { state, started_at: start, ended_at: end } of steps) {
    if (!start || state === "dropped" || state === "overtaken") continue;
    if (!end) return "";
    any = true;
    seconds += Math.max(0, (Date.parse(end) - Date.parse(start)) / 1000);
  }
  if (!any) return "";
  if (seconds < 1) return "under 1 s";
  if (seconds < 90) return `${Math.round(seconds)} s`;
  const minutes = Math.round(seconds / 60);
  return minutes < 90
    ? `${minutes} min`
    : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

/** Days without a run before this one. */
export function madeUp(missed: number): string {
  if (missed === 0) return "";
  return missed === 1
    ? "The day before had no run. This one makes up for it."
    : `The ${missed} days before had no run. This one makes up for all of them.`;
}
