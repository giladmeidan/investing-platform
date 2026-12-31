// The words for the questions to the floor and their answers.
import type { components } from "./api-types";

type Schemas = components["schemas"];
export type AskPage = Schemas["AskPage"];
export type Question = Schemas["ShownQuestion"];
export type About = Schemas["AboutCompany"];
export type AnswerSentence = Schemas["AnswerSentence"];
export type Refused = Schemas["RefusedSentence"];

const DOING: Record<Question["doing"], string> = {
  understanding: "finding out what to look for",
  answering: "searching what is stored, and writing",
  checking: "checking the facts",
};

/** What it is doing now. How many steps there are is known once the answer is written. */
export function progress({ doing, steps, steps_done: done }: Question): string {
  const step = steps === null ? done + 1 : Math.min(done + 1, steps);
  return `Step ${step}${steps === null ? "" : ` of ${steps}`}, ${DOING[doing]}`;
}

/** The line above an answer that is not a whole one. */
export function headline(question: Question): string | null {
  if (question.outcome === "unseen") return "The floor cannot see that.";
  if (question.outcome === "nothing_stood") return "The floor has no answer that stands.";
  if (question.outcome === "partly") return "The floor sees only a part of it.";
  return null;
}

/** How an older question ended, beside it in the list. */
export function ending(question: Question): string {
  if (question.state === "running") return "being answered";
  if (question.state !== "done") return "not answered";
  if (question.advice && question.outcome === "answered") {
    const sides = new Set(
      question.answer.flatMap((about) => about.sentences.map((one) => one.side)),
    );
    return sides.has("for") && sides.has("against") ? "both sides" : "one side only";
  }
  return {
    answered: "answered",
    partly: "answered in part",
    unseen: "the floor cannot see that",
    nothing_stood: "no answer that stands",
  }[question.outcome ?? "nothing_stood"];
}
