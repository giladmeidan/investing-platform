import { revalidatePath } from "next/cache";
import Link from "next/link";
import { redirect } from "next/navigation";
import { lookForIdea } from "../lib/api";
import { day } from "../lib/figures";
import {
  FINDING,
  FRAME,
  HOLDS,
  type IdeaCard,
  type IdeaLine,
  type IdeaPanel,
  type IdeaPoint,
  type IdeaRow,
  type IdeaRun,
  MEANS,
  OUTCOME,
  PART,
  progress,
} from "../lib/ideas";
import { money } from "../lib/prices";
import { statusEveryMs } from "../lib/settings";
import { callCost, dollars } from "../lib/spending";
import { SubmitButton } from "./refresh";
import { Retry } from "./retry";
import { Sources } from "./sources";
import { Time } from "./time";

const LINK = "underline decoration-faint underline-offset-4 hover:decoration-accent";
const COLOUR: Record<IdeaRow["outcome"], string> = {
  stands: "border-good/50 text-good",
  doubts: "border-accent/50 text-accent",
  rejected: "border-bad/50 text-bad",
  none: "border-line text-dim",
};
const companyOf = (ticker: string) => `/companies/${encodeURIComponent(ticker)}`;

function Outcome({ outcome }: { outcome: IdeaRow["outcome"] }) {
  return (
    <span
      className={`rounded-sm border px-1.5 py-px text-xs whitespace-nowrap ${COLOUR[outcome]}`}
    >
      {OUTCOME[outcome]}
    </span>
  );
}

const titleOf = (idea: IdeaRow) =>
  idea.outcome === "none" ? "Looked, and found no reason to buy" : idea.title;

// --- On the company's page

/** The button, how the last look stands, and what came of the others. */
export function IdeasPanel({ page, failed }: { page: IdeaPanel; failed?: boolean }) {
  return (
    <section
      id="idea"
      aria-label="Ideas"
      className="border-b border-line px-4 py-5 text-sm sm:px-6"
    >
      <h2 className="mb-2 font-semibold">Ideas</h2>
      {page.ideas.length > 0 && (
        <ul className="mb-3 space-y-1.5">
          {page.ideas.map((idea) => (
            <li key={idea.id}>
              <Outcome outcome={idea.outcome} />{" "}
              <Link href={`/ideas/${idea.id}`} className={LINK}>
                <bdi>{titleOf(idea) || "An idea without a title"}</bdi>
              </Link>
              <span className="text-dim">
                , <Time at={idea.made_at} />
              </span>
            </li>
          ))}
        </ul>
      )}
      <Looking page={page} failed={failed} />
    </section>
  );
}

function Looking({ page, failed }: { page: IdeaPanel; failed?: boolean }) {
  const { ticker, run, why_not: whyNot } = page;
  async function look() {
    "use server";
    const answer = await lookForIdea(ticker);
    revalidatePath("/ideas", "layout");
    revalidatePath("/companies", "layout");
    redirect(`${companyOf(ticker)}${answer.ok ? "" : "?look=failed"}#idea`);
  }
  if (run?.state === "running") {
    return (
      <div role="status">
        <p>
          <strong className="font-semibold text-accent">Looking for an idea.</strong>{" "}
          {progress(run)}. It takes a few minutes, and you can leave this page.
        </p>
        <Retry everyMs={statusEveryMs()} />
      </div>
    );
  }
  return (
    <div className="space-y-3">
      {failed && (
        <p role="status">
          <strong className="font-semibold text-bad">It was not started.</strong> The
          app&apos;s API did not answer. Try again in a moment.
        </p>
      )}
      {run && <Ended run={run} />}
      {whyNot ? (
        <p className="max-w-[80ch] text-dim">
          <strong className="font-semibold text-ink">No new idea now.</strong> {whyNot}
        </p>
      ) : (
        <form action={look} className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <SubmitButton pendingText="Starting">
            {run?.goes_on ? "Go on with the idea" : "Look for an idea"}
          </SubmitButton>
          <p className="max-w-[70ch] text-dim">
            One AI makes the case for buying, another writes the case against without
            seeing it, and a third checks the facts. Often there is no idea. It takes a
            few minutes and costs {dollars(page.one_run_limit)} at most.
          </p>
        </form>
      )}
    </div>
  );
}

function Ended({ run }: { run: IdeaRun }) {
  if (run.state === "done") return null;
  return (
    <p role="status" className="max-w-[80ch]">
      <strong className="font-semibold text-bad">
        The look of <Time at={run.started_at} />{" "}
        {run.state === "interrupted" ? "was interrupted." : "gave no card."}
      </strong>{" "}
      {run.state === "interrupted" ? "The app stopped in the middle of it." : run.why}{" "}
      {run.goes_on && "Going on pays for no finished step again. "}
      <span className="text-dim">It has cost {callCost(run.cost)}.</span>
    </p>
  );
}

// --- The list

/** All that were ever logged, also what was rejected. */
export function IdeaList({ ideas }: { ideas: IdeaRow[] }) {
  return (
    <ul aria-label="All ideas">
      {ideas.map((idea) => (
        <li
          key={idea.id}
          className="relative border-b border-line px-4 py-3 hover:bg-raised sm:px-6"
        >
          <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <span className="font-mono text-sm font-medium text-accent">
              {idea.ticker}
            </span>
            <Link
              href={`/ideas/${idea.id}`}
              className={`max-w-[72ch] after:absolute after:inset-0 ${LINK} ${idea.outcome === "none" || idea.outcome === "rejected" ? "text-dim" : ""}`}
            >
              <bdi>{titleOf(idea) || "An idea without a title"}</bdi>
            </Link>
            <Outcome outcome={idea.outcome} />
          </div>
          <p className="mt-0.5 text-xs text-dim">
            {idea.name}, <Time at={idea.made_at} />
            {idea.frame && `. ${FRAME[idea.frame]}`}
          </p>
        </li>
      ))}
    </ul>
  );
}

// --- The card

/** The card. Its sentences are models', and their sources are outside text. */
export function Card({ card }: { card: IdeaCard }) {
  const { idea } = card;
  const none = idea.outcome === "none";
  return (
    <>
      <Verdict card={card} />
      <Terms card={card} />
      {none ? (
        <Box title="Why there is no idea">
          <Points points={card.reason} />
        </Box>
      ) : (
        <>
          <div className="lg:grid lg:grid-cols-2 lg:divide-x lg:divide-line lg:border-b lg:border-line">
            <Box title="The case for" bare>
              <Points points={card.case} challenged />
            </Box>
            <Box
              title="The case against"
              bare
              about="Written by the challenger before it saw the case for."
            >
              <Points points={card.against} />
            </Box>
          </div>
          {card.movers.length > 0 && (
            <Box title="What could move the price">
              <Points points={card.movers} challenged />
            </Box>
          )}
          <WrongIf card={card} />
        </>
      )}
      <Box title="What the floor has not seen">
        <ul className="max-w-[72ch] list-disc space-y-1 pl-4 text-sm">
          {card.unseen.map((one) => (
            <li key={one}>{one}</li>
          ))}
        </ul>
      </Box>
      <TakenOut card={card} />
      <About card={card} />
    </>
  );
}

function Box(props: {
  title: string;
  about?: string;
  bare?: boolean;
  children: React.ReactNode;
}) {
  return (
    <section
      aria-label={props.title}
      className={`border-b border-line px-4 py-5 sm:px-6 ${props.bare ? "lg:border-b-0" : ""}`}
    >
      <h2 className="mb-3 text-lg font-semibold">{props.title}</h2>
      {props.about && <p className="-mt-2 mb-3 text-sm text-dim">{props.about}</p>}
      {props.children}
    </section>
  );
}

function Verdict({ card }: { card: IdeaCard }) {
  const { idea } = card;
  return (
    <div className="border-b border-line px-4 py-5 sm:px-6">
      {idea.title && (
        <p className="mb-2 max-w-[48ch] text-xl leading-snug font-semibold">
          <bdi>{idea.title}</bdi>
        </p>
      )}
      <p className="max-w-[72ch] text-sm">
        <Outcome outcome={idea.outcome} />{" "}
        <span className="text-dim">{MEANS[idea.outcome]}</span>
      </p>
      {idea.outcome !== "none" && (
        <p className="mt-2 max-w-[72ch] leading-relaxed">
          <span className="text-dim">The challenger: </span>
          {card.why ? (
            <bdi>{card.why}</bdi>
          ) : (
            <span className="text-dim">its reason did not pass the checks.</span>
          )}
        </p>
      )}
      {card.lost_a_point && (
        <p className="mt-2 max-w-[72ch] text-sm text-accent">
          A point of the case had no fact left after the check. The challenger had judged
          the case with it.
        </p>
      )}
    </div>
  );
}

function Terms({ card }: { card: IdeaCard }) {
  const { idea, price } = card;
  return (
    <dl className="flex flex-wrap gap-x-10 gap-y-3 border-b border-line bg-panel px-4 py-3 text-sm sm:px-6">
      <Term name="Price when written">
        <span className="font-mono">{money(price.value, price.currency)}</span>
        <span className="block text-xs text-dim">
          close of {day(price.day)}, {price.source}
        </span>
      </Term>
      {idea.frame && (
        <Term name="Time frame">
          {FRAME[idea.frame]}
          {card.ends_on && (
            <span className="block text-xs text-dim">ends {day(card.ends_on)}</span>
          )}
        </Term>
      )}
      {card.event && card.event_on && (
        <Term name={`Waits for ${day(card.event_on)}`}>
          <Line line={card.event} />
        </Term>
      )}
      {idea.frame === "short" && !(card.event && card.event_on) && (
        <Term name="Waits for">
          No event with a day: what the analyst named did not pass the check.
        </Term>
      )}
      <Term name="Written">
        <Time at={idea.made_at} />
        <span className="block text-xs text-dim">never changed since</span>
      </Term>
    </dl>
  );
}

function Term({ name, children }: { name: string; children: React.ReactNode }) {
  return (
    <div className="max-w-[44ch]">
      <dt className="text-xs text-dim">{name}</dt>
      <dd>{children}</dd>
    </div>
  );
}

function Line({ line }: { line: IdeaLine }) {
  return (
    <div className="max-w-[72ch] leading-relaxed">
      <bdi>{line.text}</bdi>
      {line.kind === "statement" && line.sources.length === 0 ? (
        <p className="font-mono text-xs text-dim">Source: our prices</p>
      ) : (
        <Sources sources={line.sources} quotes={line.quotes} />
      )}
      {line.note && <p className="mt-1 text-sm text-accent">{line.note}</p>}
    </div>
  );
}

function Points({ points, challenged }: { points: IdeaPoint[]; challenged?: boolean }) {
  if (points.length === 0) {
    return (
      <p className="max-w-[68ch] text-sm text-dim">
        Nothing here. No fact for it stood after the checks.
      </p>
    );
  }
  return (
    <ol className="space-y-6">
      {points.map((point) => (
        <li key={point.facts.map((fact) => fact.text).join(" ")}>
          <div className="space-y-2">
            {point.facts.map((fact) => (
              <Line key={fact.text} line={fact} />
            ))}
          </div>
          {point.view ? (
            <p className="mt-2 max-w-[72ch] leading-relaxed text-ink/90">
              <span className="text-sm text-dim">What it makes of that: </span>
              <bdi>{point.view}</bdi>
            </p>
          ) : (
            <p className="mt-2 max-w-[72ch] text-sm text-accent">
              What it made of that did not pass the check and was taken out.
              {challenged &&
                point.holds &&
                " The challenger had judged the point with it."}
            </p>
          )}
          {challenged && <Answer point={point} />}
        </li>
      ))}
    </ol>
  );
}

const HELD: Record<NonNullable<IdeaPoint["holds"]>, string> = {
  holds: "text-good",
  weak: "text-accent",
  fails: "text-bad",
};

function Answer({ point }: { point: IdeaPoint }) {
  return (
    <p className="mt-2 max-w-[72ch] border-l border-line pl-3 text-sm">
      <span className="text-dim">The challenger: </span>
      {point.holds ? (
        <>
          <strong className={`font-semibold ${HELD[point.holds]}`}>
            {HOLDS[point.holds]}.
          </strong>{" "}
          <bdi>{point.answer}</bdi>
        </>
      ) : (
        "no answer on this point that passed the checks."
      )}
    </p>
  );
}

function WrongIf({ card }: { card: IdeaCard }) {
  return (
    <Box
      title="The idea is wrong if"
      about="The levels are the floor's own judgement. They stand in no report."
    >
      <div className="space-y-4 text-sm">
        {card.tests.length === 0 && (
          <p className="text-dim">The analyst gave no level that the app can check.</p>
        )}
        <div hidden={card.tests.length === 0}>
          <h3 className="mb-1 text-dim">One of these happens, which the app can check</h3>
          <ul className="max-w-[72ch] list-disc space-y-1 pl-4">
            {card.tests.map((test) => (
              <li key={test.words}>{test.words}</li>
            ))}
          </ul>
        </div>
        {card.watch.length > 0 && (
          <div>
            <h3 className="mb-1 text-dim">Or one of these, which only you can check</h3>
            <ul className="max-w-[72ch] list-disc space-y-1 pl-4">
              {card.watch.map((one) => (
                <li key={one}>
                  <bdi>{one}</bdi>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </Box>
  );
}

/** What did not stand. No part of the card, so it is folded away and dimmed. */
function TakenOut({ card }: { card: IdeaCard }) {
  if (card.taken_out.length === 0) return null;
  const { length } = card.taken_out;
  return (
    <section
      aria-label="Taken out after the check"
      className="border-b border-line px-4 py-5 text-sm sm:px-6"
    >
      <details>
        <summary className="cursor-pointer font-semibold hover:text-accent">
          {length === 1 ? "1 sentence was" : `${length} sentences were`} taken out after
          the check
        </summary>
        <p className="mt-2 mb-3 max-w-[72ch] text-dim">
          Do not rely on these. They are here so that you can judge the check.
        </p>
        <ul className="space-y-4">
          {card.taken_out.map((one) => (
            <li key={`${one.part} ${one.text}`} className="max-w-[72ch] leading-relaxed">
              <p className="text-dim">
                <s>
                  <bdi>{one.text}</bdi>
                </s>{" "}
                ({PART[one.part]})
              </p>
              <p>
                <strong className="font-semibold">{FINDING[one.finding]}.</strong>
                {one.why && (
                  <>
                    {" "}
                    The checker: <bdi>{one.why}</bdi>
                  </>
                )}
              </p>
              <Sources sources={one.sources} />
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}

function About({ card }: { card: IdeaCard }) {
  const model = (name: string) => <span className="font-mono text-xs">{name}</span>;
  return (
    <section
      aria-label="How this was made"
      className="max-w-[88ch] space-y-2 px-4 py-5 text-sm text-dim sm:px-6"
    >
      <h2 className="font-semibold text-ink">How this was made</h2>
      <p>
        From the company file, the announcements since the last report, our figures and
        our prices, and nothing else. Nobody knows whether the share will rise, and this
        floor does not either. The app never trades. You decide.
      </p>
      {card.idea.outcome !== "none" && (
        <p>
          {card.revised
            ? "The analyst revised the case once after the objections. There is never a second revision."
            : "The case was not revised."}
        </p>
      )}
      {card.left_out > 0 && (
        <p>
          The check by code left out{" "}
          {card.left_out === 1 ? "1 sentence" : `${card.left_out} sentences`} before the
          fact checker read the rest.
        </p>
      )}
      {card.withheld > 0 && (
        <p className="text-accent">
          {card.withheld === 1 ? "1 passage was" : `${card.withheld} passages were`} not
          given to the models, because of words that read like instructions to a machine.
        </p>
      )}
      <p>
        Written by {card.answered_by}: analyst {model(card.analyst)}, challenger{" "}
        {model(card.challenger)}, reader {model(card.reader)}, fact checker{" "}
        {model(card.checker)}, version {card.prompts} of our questions. It cost{" "}
        {callCost(card.cost)}.
      </p>
    </section>
  );
}
