// The words for a company's file on the screen.
import type { components } from "./api-types";
import { day } from "./figures";
import { REPORT } from "./reports";

type Schemas = components["schemas"];
export type FilePage = Schemas["FilePage"];
export type CompanyFile = Schemas["ShownFile"];
export type Run = Schemas["RunState"];
export type Sentence = Schemas["ShownSentence"];
export type Source = Schemas["AnswerSentence"]["sources"][number];
export type Finding = Schemas["ShownFinding"];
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

const DOING: Record<NonNullable<Run["doing"]>, string> = {
  reading: "reading the reports",
  writing: "writing",
  checking: "checking the facts",
  correcting: "correcting what did not stand",
};

/** How far a run is: "Step 2 of 6". The checks come on top once it is known how many. */
export function progress(run: Run): string {
  if (run.steps === null || run.doing === null) return "Starting";
  const now = Math.min(run.steps_done + 1, run.steps);
  return `Step ${now} of ${run.steps}, ${DOING[run.doing]}`;
}

/** What is wrong with a sentence, before the checker's own words. */
export const FINDING: Record<
  Finding["finding"] | NonNullable<Finding["second"]>,
  string
> = {
  supported: "Supported",
  partly: "Only partly in its source",
  not_supported: "Not in its source",
  advice: "Advice about the shares",
  no_quote: "The checker could not show the words of the source for it",
  no_answer: "The checker gave no usable answer about it",
  by_code: "Refused by the check by code",
  unchanged: "It came back unchanged",
  double: "Another sentence says the same",
};

/** Who checked how many sentences, and what came of it. */
export function checkCounts(file: CompanyFile) {
  const all = file.sections.flatMap((section) => section.sentences);
  const corrected = all.filter((one) => one.corrected).length;
  const byCode = all.filter((one) => one.checked_by === "code" && !one.corrected).length;
  const removed = file.removed.length;
  const stood = all.length - corrected - byCode;
  // Those that code refused at once were not given to the checker as they were.
  const refused = [...all.map((one) => one.corrected), ...file.removed];
  const early = refused.filter((one) => one?.finding === "by_code").length;
  const read = stood + corrected + removed - early;
  return { read, stood, corrected, removed, byCode, early };
}

export const sentences = (count: number) =>
  count === 1 ? "1 sentence" : `${count} sentences`;

export function sourceName(source: Source): string {
  if (source.kind === "figure") return "our figures";
  if (source.kind === "announcement")
    return `announcement of ${day(source.filed_on)}, ${source.passage}`;
  const name = REPORT[source.which].toLowerCase();
  const until = source.period_end ? ` to ${day(source.period_end)},` : "";
  return `${name}${until} ${source.number}`;
}
