// The words for a company's file on the screen.
import type { components } from "./api-types";
import { REPORT } from "./reports";

type Schemas = components["schemas"];
export type FilePage = Schemas["FilePage"];
export type CompanyFile = Schemas["ShownFile"];
export type Run = Schemas["RunState"];
export type Sentence = Schemas["ShownSentence"];
export type Source = Sentence["sources"][number];
type SectionName = Schemas["ShownSection"]["name"];

export const SECTION: Record<SectionName, string> = {
  business: "What it does",
  earning: "How it earns",
  changes: "What changed",
  risks: "Main risks",
};

/** What the button does now. */
export function buttonText({ run, file }: FilePage): string {
  if (run?.goes_on) return "Go on with the file";
  return file ? "Write it again" : "Write the file";
}

/** How far a run is: "Step 2 of 6". */
export function progress(run: Run): string {
  if (run.steps === null) return "Starting";
  const now = Math.min(run.steps_done + 1, run.steps);
  const what = now === run.steps ? "writing" : "reading the reports";
  return `Step ${now} of ${run.steps}, ${what}`;
}

export function sourceName(source: Source): string {
  if (source.kind === "figure") return "our figures";
  return `${REPORT[source.which].toLowerCase()} ${source.number}`;
}
