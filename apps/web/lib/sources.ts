// How the source of a sentence is named, for all that the agents write.
import type { components } from "./api-types";
import { day } from "./figures";
import { REPORT } from "./reports";

export type AnySource = components["schemas"]["IdeaLine"]["sources"][number];

export function sourceName(source: AnySource): string {
  if (source.kind === "figure") return "our figures";
  if (source.kind === "announcement") {
    return `${source.form} of ${day(source.filed_on)}, ${source.number}`;
  }
  return `${REPORT[source.which].toLowerCase()} ${source.number}`;
}
