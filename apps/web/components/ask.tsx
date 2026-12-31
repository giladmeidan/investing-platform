import { revalidatePath } from "next/cache";
import Link from "next/link";
import { redirect } from "next/navigation";
import { askTheFloor, hideQuestion } from "../lib/api";
import {
  type About,
  type AnswerSentence,
  type AskPage,
  ending,
  headline,
  progress,
  type Question,
} from "../lib/ask";
import { FINDING, sentences } from "../lib/file";
import { statusEveryMs } from "../lib/settings";
import { callCost, dollars } from "../lib/spending";
import { SubmitButton } from "./refresh";
import { Retry } from "./retry";
import { LINK, Quotes, Sources } from "./sources";
import { Time } from "./time";

/** What did not work after a press, in the address of the page. */
export type Pressed = keyof typeof PRESSED | undefined;
const PRESSED = {
  failed: "The app's API did not answer. Try again in a moment.",
  empty: "There was no question in it.",
  long: "It was too long.",
  busy: "Another question was being answered. Ask again when it is done.",
  off: "Nothing could be asked then.",
};
/** Only words that the page knows, whatever stands in its address. */
export function pressedOf(said: unknown): Pressed {
  return Object.keys(PRESSED).find((one) => one === said) as Pressed;
}

type Props = { page: AskPage; hidden: boolean; pressed: Pressed };

/** The question, the newest answer open, and the ones before it. */
export function Ask({ page, hidden, pressed }: Props) {
  const [first, ...older] = page.questions;
  return (
    <>
      {!hidden && <NewQuestion page={page} pressed={pressed} />}
      {hidden && (
        <p className="border-b border-line px-4 py-2.5 text-sm sm:px-6">
          Hidden questions.{" "}
          <Link href="/ask" className={LINK}>
            Back to Ask
          </Link>
        </p>
      )}
      {first ? (
        <article
          aria-label="Newest question"
          className="border-b border-line px-4 py-5 sm:px-6"
        >
          <h2 className="max-w-[68ch] text-lg font-semibold wrap-anywhere">
            <bdi>{first.question}</bdi>
          </h2>
          <Body question={first} />
        </article>
      ) : (
        <p className="px-4 py-5 text-sm text-dim sm:px-6">
          {hidden ? "Nothing is hidden." : "No question yet."}
        </p>
      )}
      {older.length > 0 && (
        <section aria-label="Earlier questions" className="border-b border-line">
          <h2 className="px-4 pt-5 pb-2 text-sm font-semibold sm:px-6">
            Earlier questions
          </h2>
          {older.map((question) => (
            <details key={question.id} className="border-t border-line">
              <summary className="cursor-pointer px-4 py-2 text-sm wrap-anywhere hover:bg-raised sm:px-6">
                <bdi>{question.question}</bdi>
                <span className="ml-3 text-xs text-dim">
                  <Time at={question.asked_at} />, {ending(question)}
                </span>
              </summary>
              <div className="px-4 pb-5 sm:px-6">
                <Body question={question} />
              </div>
            </details>
          ))}
        </section>
      )}
      <p className="space-x-4 px-4 py-4 text-sm text-dim sm:px-6">
        {page.more > 0 && (
          <span>
            {page.more === 1 ? "1 older one is" : `${page.more} older ones are`} kept, and
            not shown.
          </span>
        )}
        {!hidden && page.hidden > 0 && (
          <Link href="/ask?hidden=1" className={LINK}>
            {page.hidden === 1 ? "1 hidden question" : `${page.hidden} hidden questions`}
          </Link>
        )}
      </p>
      {page.running && <Retry everyMs={statusEveryMs()} />}
    </>
  );
}

function NewQuestion({ page, pressed }: { page: AskPage; pressed: Pressed }) {
  async function send(form: FormData) {
    "use server";
    const answer = await askTheFloor(String(form.get("question") ?? ""));
    revalidatePath("/ask");
    const wrong = answer.ok ? answer.data.problem : "failed";
    redirect(wrong ? `/ask?pressed=${wrong}` : "/ask");
  }
  return (
    <section
      aria-label="New question"
      className="space-y-3 border-b border-line px-4 py-5 text-sm sm:px-6"
    >
      {pressed && (
        <p role="status" className="max-w-[80ch]">
          <strong className="font-semibold text-bad">It was not asked.</strong>{" "}
          {PRESSED[pressed]}
        </p>
      )}
      {page.why_not ? (
        <p className="max-w-[80ch] text-dim">
          <strong className="font-semibold text-ink">Nothing can be asked now.</strong>{" "}
          {page.why_not}
        </p>
      ) : page.running ? (
        <p className="text-dim">
          One question is answered at a time. The next one can follow in a moment.
        </p>
      ) : (
        <form action={send} className="max-w-[72ch] space-y-3">
          <label htmlFor="question" className="block font-semibold">
            Ask about the companies on your list
          </label>
          <textarea
            id="question"
            name="question"
            required
            rows={2}
            maxLength={page.question_characters}
            placeholder="What did this company say about China?"
            className="block w-full rounded-sm border border-line bg-panel px-3 py-2 text-base placeholder:text-dim"
          />
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <SubmitButton pendingText="Asking">Ask</SubmitButton>
            <p className="text-dim">
              <strong className="font-semibold text-ink">
                It costs {dollars(page.highest)} at most
              </strong>
              , and usually much less.
            </p>
          </div>
        </form>
      )}
      <p className="max-w-[80ch] text-xs text-dim">
        The floor looks in the latest annual and quarterly report, the announcements of
        the last year and the figures of each company. It cannot see news, share prices,
        other companies, what analysts expect, or ideas. It never says whether to buy or
        sell.
      </p>
    </section>
  );
}

function Body({ question }: { question: Question }) {
  if (question.state === "running") {
    return (
      <p role="status" className="mt-2 text-sm">
        <strong className="font-semibold text-accent">Being answered.</strong>{" "}
        {progress(question)}. It takes about a minute, and you can leave this page.
      </p>
    );
  }
  const line = headline(question);
  return (
    <div className="mt-3 space-y-4">
      {question.state !== "done" && (
        <p role="status" className="max-w-[80ch] text-sm">
          <strong className="font-semibold text-bad">Not answered.</strong>{" "}
          {question.state === "interrupted"
            ? "The app stopped in the middle of it. Ask again."
            : question.why}
        </p>
      )}
      {line && <p className="font-semibold text-accent">{line}</p>}
      {question.answer.length > 0 && question.refused.length > 0 && (
        <p className="max-w-[72ch] text-sm">
          {sentences(question.refused.length)} did not pass the checks, so something may
          be missing here. What was taken out stands below.
        </p>
      )}
      {question.outcome === "nothing_stood" && (
        <p className="max-w-[72ch] text-sm">
          It wrote something, but no sentence passed the checks.
          {question.refused.length > 0 && " What was taken out stands below."}
        </p>
      )}
      {question.advice && question.answer.length > 0 && (
        <p className="max-w-[72ch] text-sm">
          The floor does not say what to do with a share. These are facts for both sides,
          and you decide.
        </p>
      )}
      {question.answer.map((about) => (
        <Company key={about.ticker} about={about} sides={question.advice} />
      ))}
      {question.unseen.length > 0 && (
        <div className="max-w-[72ch] text-sm">
          <p className="font-semibold">What the floor cannot see</p>
          <ul className="mt-1 list-disc space-y-1 pl-5">
            {question.unseen.map((one) => (
              <li key={one}>
                <bdi>{one}</bdi>
              </li>
            ))}
          </ul>
        </div>
      )}
      <TakenOut question={question} />
      <Made question={question} />
    </div>
  );
}

type CompanyProps = { about: About; sides: boolean };

function Company({ about, sides }: CompanyProps) {
  const of = (side: AnswerSentence["side"]) =>
    about.sentences.filter((one) => one.side === side);
  return (
    <section aria-label={about.name} className="space-y-3">
      <h3 className="font-semibold">{about.name}</h3>
      <List of={of("none")} />
      {sides && (
        <>
          <Side title="What speaks for it" of={of("for")} />
          <Side title="What speaks against it" of={of("against")} />
        </>
      )}
    </section>
  );
}

function Side({ title, of }: { title: string; of: AnswerSentence[] }) {
  return (
    <div className="space-y-2">
      <h4 className="text-sm font-semibold text-accent">{title}</h4>
      {of.length === 0 ? (
        <p className="max-w-[72ch] text-sm text-dim">
          Nothing was found that passed the checks. That does not mean there is nothing.
        </p>
      ) : (
        <List of={of} />
      )}
    </div>
  );
}

function List({ of }: { of: AnswerSentence[] }) {
  if (of.length === 0) return null;
  return (
    <ul className="space-y-3">
      {of.map((one) => (
        <li key={one.text} className="max-w-[72ch] leading-relaxed">
          <bdi>{one.text}</bdi>
          <Sources sources={one.sources} quotes={one.quotes} />
        </li>
      ))}
    </ul>
  );
}

/** Not part of the answer, so it is folded, dimmed and struck through. */
function TakenOut({ question }: { question: Question }) {
  const { refused } = question;
  if (refused.length === 0) return null;
  return (
    <details className="max-w-[72ch] text-sm">
      <summary className="cursor-pointer text-accent">
        {sentences(refused.length)} {refused.length === 1 ? "was" : "were"} taken out by
        the checks
      </summary>
      <p className="mt-2 text-dim">
        Do not rely on {refused.length === 1 ? "it" : "them"}.{" "}
        {refused.length === 1 ? "It is" : "They are"} here so that you can judge the
        checks.
      </p>
      <ul className="mt-2 space-y-4 border-l border-line pl-3">
        {refused.map((one) => (
          <li key={one.text}>
            <p className="text-dim">
              <s>
                <bdi>{one.text}</bdi>
              </s>{" "}
              ({one.company})
            </p>
            <p>
              <strong className="font-semibold">{FINDING[one.finding]}.</strong>
              {one.why && one.finding !== "no_quote" && (
                <>
                  {" "}
                  {one.finding !== "by_code" && "The checker: "}
                  <bdi>{one.why}</bdi>
                </>
              )}
            </p>
            <Quotes quotes={one.quotes} />
            <Sources sources={one.sources} />
          </li>
        ))}
      </ul>
    </details>
  );
}

/** Where it looked, who answered, what it cost, and the way to put it out of sight. */
function Made({ question }: { question: Question }) {
  const { id, hidden, searched, withheld } = question;
  async function hide() {
    "use server";
    const answer = await hideQuestion(id, !hidden);
    revalidatePath("/ask");
    const back = hidden ? "/ask?hidden=1" : "/ask";
    redirect(answer.ok ? back : "/ask?pressed=failed");
  }
  return (
    <div className="space-y-2 text-xs text-dim">
      {searched.length > 0 && (
        <details>
          <summary className="cursor-pointer hover:text-accent">
            Where the floor looked
          </summary>
          <ul className="mt-1 max-w-[80ch] space-y-1 border-l border-line pl-3">
            {searched.map((one) => (
              <li key={one}>{one}.</li>
            ))}
          </ul>
        </details>
      )}
      {withheld > 0 && (
        <p className="text-accent">
          {withheld === 1 ? "1 passage was" : `${withheld} passages were`} not given to
          the models, because {withheld === 1 ? "it reads" : "they read"} like
          instructions to a machine.
        </p>
      )}
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <p>
          Asked <Time at={question.asked_at} />, answered by {question.answered_by}. It
          cost {callCost(question.cost)}.
        </p>
        <form action={hide}>
          <SubmitButton pendingText="Wait">{hidden ? "Show again" : "Hide"}</SubmitButton>
        </form>
      </div>
    </div>
  );
}
