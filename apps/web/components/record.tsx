import { revalidatePath } from "next/cache";
import Link from "next/link";
import { redirect } from "next/navigation";
import { checkIdea, endIdea, sayAboutIdea } from "../lib/api";
import { day } from "../lib/figures";
import { FRAME, type IdeaRow } from "../lib/ideas";
import {
  againstIndex,
  type End,
  type Feedback,
  HOW,
  type IdeaRecord,
  OPINION,
  REASON,
  type RecordPage,
  type RecordRow,
  type Result,
  resultWords,
  splitWords,
  tallyWords,
} from "../lib/record";
import { LINK, Outcome, titleOf } from "./ideas";
import { Old } from "./old";
import { SubmitButton } from "./refresh";
import { Time } from "./time";

const FIELD =
  "block w-full rounded-sm border border-line bg-panel px-3 py-2 text-base placeholder:text-dim";
const BOX = "border-b border-line px-4 py-5 text-sm sm:px-6";

// --- The list

/** All ideas: open, ended, rejected, and the looks that found none. */
export function Ideas({ page }: { page: RecordPage }) {
  const kept = page.rows.filter((row) => row.idea.outcome !== "rejected");
  const rejected = page.rows.filter((row) => row.idea.outcome === "rejected");
  return (
    <>
      {page.rows.length > 0 && <InNumbers page={page} />}
      <Group title="Open" rows={kept.filter((row) => !row.end)} />
      <Group title="Ended" rows={kept.filter((row) => row.end)} />
      <Group
        title="Rejected"
        about="Followed like the others, so that the challenger can be judged too."
        rows={rejected}
      />
      <NoIdeas ideas={page.none} />
    </>
  );
}

function InNumbers({ page }: { page: RecordPage }) {
  const { kept, rejected, least_ended: least } = page.summary;
  const said = Object.entries(page.summary.opinions).map(
    ([opinion, count]) =>
      `${count} ${OPINION[opinion as keyof typeof OPINION].toLowerCase()}`,
  );
  return (
    <section aria-label="In numbers" className={`${BOX} bg-panel`}>
      <h2 className="mb-2 text-lg font-semibold">In numbers</h2>
      <dl className="max-w-[80ch] space-y-2">
        {(
          [
            ["Let through by the challenger", kept],
            ["Rejected by the challenger", rejected],
          ] as const
        ).map(
          ([name, tally]) =>
            tally.logged > 0 && (
              <div key={name}>
                <dt className="font-semibold">{name}</dt>
                <dd>
                  {tallyWords(tally)}{" "}
                  <span className="text-dim">{againstIndex(tally, least)}</span>
                </dd>
              </div>
            ),
        )}
        {said.length > 0 && (
          <div>
            <dt className="font-semibold">What you said</dt>
            <dd>{said.join(", ")}.</dd>
          </div>
        )}
      </dl>
      <p className="mt-3 max-w-[80ch] text-xs text-dim">
        Changes of the price alone, since each idea was logged. Dividends are not counted,
        neither for the shares nor for the index.
      </p>
    </section>
  );
}

function Group(props: { title: string; about?: string; rows: RecordRow[] }) {
  const { title, about, rows } = props;
  if (rows.length === 0) return null;
  return (
    <section aria-label={title}>
      <div className="border-b border-line px-4 pt-5 pb-2 sm:px-6">
        <h2 className="text-lg font-semibold">
          {title} <span className="font-mono text-xs text-dim">{rows.length}</span>
        </h2>
        {about && <p className="text-sm text-dim">{about}</p>}
      </div>
      <ul>
        {rows.map((row) => (
          <Row key={row.idea.id} idea={row.idea}>
            {row.you_check && (
              <p className="text-sm text-accent">
                Time for you to check what the app cannot.
              </p>
            )}
            {row.end && <p className="text-sm">{endWords(row.end)}</p>}
            <p className="text-sm">
              {resultWords(row.result)}
              {row.result.old && <Old />}
            </p>
            {row.opinion && (
              <p className="text-xs text-dim">You: {OPINION[row.opinion]}</p>
            )}
          </Row>
        ))}
      </ul>
    </section>
  );
}

function NoIdeas({ ideas }: { ideas: IdeaRow[] }) {
  if (ideas.length === 0) return null;
  return (
    <section aria-label="No idea">
      <h2 className="border-b border-line px-4 pt-5 pb-2 text-lg font-semibold sm:px-6">
        No idea <span className="font-mono text-xs text-dim">{ideas.length}</span>
      </h2>
      <ul>
        {ideas.map((idea) => (
          <Row key={idea.id} idea={idea} />
        ))}
      </ul>
    </section>
  );
}

function Row({ idea, children }: { idea: IdeaRow; children?: React.ReactNode }) {
  return (
    <li className="relative border-b border-line px-4 py-3 hover:bg-raised sm:px-6">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="font-mono text-sm font-medium text-accent">{idea.ticker}</span>
        <Link
          href={`/ideas/${idea.id}`}
          className={`max-w-[72ch] after:absolute after:inset-0 ${LINK}`}
        >
          <bdi>{titleOf(idea) || "An idea without a title"}</bdi>
        </Link>
        <Outcome outcome={idea.outcome} />
      </div>
      {children}
      <p className="mt-0.5 text-xs text-dim">
        {idea.name}, <Time at={idea.made_at} />
        {idea.frame && `. ${FRAME[idea.frame]}`}
      </p>
    </li>
  );
}

const endWords = (end: End) =>
  `${HOW[end.how]} on ${day(end.day)}${end.decided ? `: ${end.decided}` : ""}.`;

// --- On the card

type Failure = "end" | "check" | "feedback";
export const failureOf = (asked: unknown): Failure | undefined =>
  (["end", "check", "feedback"] as const).find((one) => one === asked);

/** How the idea did, what ended it, and what the owner does with it. */
export function Record(props: { record: IdeaRecord; watch: string[]; failed?: Failure }) {
  const { record, watch, failed } = props;
  const { row } = record;
  const { id } = row.idea;
  return (
    <>
      <section aria-label="Since it was logged" className={BOX}>
        <h2 className="mb-2 text-lg font-semibold">Since it was logged</h2>
        <HowItDid result={row.result} />
        <p className="mt-3 max-w-[72ch]">
          {row.end ? <Ended end={row.end} /> : "It is open."}
        </p>
      </section>
      {(row.you_check || record.checked_at) && (
        <YouCheck id={id} record={record} watch={watch} failed={failed === "check"} />
      )}
      <WhatYouSay
        id={id}
        said={record.feedback}
        most={record.note_characters}
        failed={failed === "feedback"}
      />
      {!row.end && (
        <EndIt id={id} most={record.note_characters} failed={failed === "end"} />
      )}
    </>
  );
}

function HowItDid({ result }: { result: Result }) {
  return (
    <div className="max-w-[72ch]">
      <p className="text-base">
        {resultWords(result)}
        {result.old && <Old />}
      </p>
      {result.why === null && (
        <p className="mt-1 text-xs text-dim">
          Since the close when it was written. The price alone: dividends are not counted.
          {result.times !== null && ` ${splitWords(result.times)}`}
          {result.old && " No newer price could be read."}
          {result.final && " It has ended, so these numbers stay as they are."}
        </p>
      )}
    </div>
  );
}

function Ended({ end }: { end: End }) {
  return (
    <>
      <strong className="font-semibold">{endWords(end)}</strong>{" "}
      {end.url && (
        <a href={end.url} target="_blank" rel="noreferrer" className={LINK}>
          Open the report
        </a>
      )}
      {end.reason && (
        <span className="mt-1 block whitespace-pre-wrap">
          <span className="text-dim">Your reason: </span>
          <bdi>{end.reason}</bdi>
        </span>
      )}
      {!end.noted && (
        <span className="mt-1 block text-dim">The next daily run records this end.</span>
      )}
    </>
  );
}

/** After a press: the card again, with a word when it was not stored. */
function back(id: number, what: Failure, stored: boolean): never {
  revalidatePath("/ideas", "layout");
  redirect(`/ideas/${id}${stored ? "" : `?failed=${what}`}#${what}`);
}

function NotStored() {
  return (
    <p role="status" className="mb-3">
      <strong className="font-semibold text-bad">It was not stored.</strong> Look at what
      the card shows now, and try again.
    </p>
  );
}

function YouCheck(props: {
  id: number;
  record: IdeaRecord;
  watch: string[];
  failed: boolean;
}) {
  const { id, record, watch } = props;
  async function answer(form: FormData) {
    "use server";
    const answered = await checkIdea(id, form.get("happened") === "yes");
    back(id, "check", answered.ok && answered.data.why_not === null);
  }
  return (
    <section id="check" aria-label="You check" className={BOX}>
      <h2 className="mb-2 text-lg font-semibold">You check</h2>
      {props.failed && <NotStored />}
      {record.checked_at && (
        <p className="mb-2 text-dim">
          You looked on <Time at={record.checked_at} /> and said:{" "}
          {record.happened ? "one of these happened." : "none of these happened."}
        </p>
      )}
      {record.row.you_check && (
        <form action={answer} className="max-w-[72ch] space-y-3">
          <p>
            <strong className="font-semibold text-accent">It is time to look.</strong> The
            app cannot see whether one of these happened, which would prove the idea
            wrong:
          </p>
          <ul className="list-disc space-y-1 pl-4">
            {watch.map((one) => (
              <li key={one}>
                <bdi>{one}</bdi>
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap items-center gap-4">
            <Choice name="happened" value="no" checked>
              None happened
            </Choice>
            <Choice name="happened" value="yes">
              One happened
            </Choice>
            <SubmitButton pendingText="Storing">Store</SubmitButton>
          </div>
        </form>
      )}
    </section>
  );
}

function Choice(props: {
  name: string;
  value: string;
  checked?: boolean;
  children: string;
}) {
  return (
    <label className="inline-flex items-center gap-2 py-1">
      <input
        type="radio"
        name={props.name}
        value={props.value}
        defaultChecked={props.checked}
        required
        className="size-4 accent-accent"
      />
      {props.children}
    </label>
  );
}

function WhatYouSay(props: {
  id: number;
  said: Feedback[];
  most: number;
  failed: boolean;
}) {
  const { id, said, most } = props;
  const [newest, ...older] = said;
  async function say(form: FormData) {
    "use server";
    const answer = await sayAboutIdea(id, {
      opinion: String(form.get("opinion")) as Feedback["opinion"],
      reason: (String(form.get("reason") ?? "") || null) as Feedback["reason"],
      note: String(form.get("note") ?? ""),
    });
    back(id, "feedback", answer.ok && answer.data.why_not === null);
  }
  return (
    <section id="feedback" aria-label="What you think of it" className={BOX}>
      <h2 className="mb-2 text-lg font-semibold">What you think of it</h2>
      {props.failed && <NotStored />}
      {newest && (
        <p className="mb-3 text-dim">
          Stored on <Time at={newest.made_at} />. When you change your mind, the old
          answer is kept too.
        </p>
      )}
      <form
        key={newest?.made_at ?? "new"}
        action={say}
        className="max-w-[72ch] space-y-3"
      >
        <fieldset className="flex flex-wrap gap-x-5 gap-y-1">
          <legend className="sr-only">Was this idea useful?</legend>
          {Object.entries(OPINION).map(([value, words]) => (
            <Choice
              key={value}
              name="opinion"
              value={value}
              checked={newest?.opinion === value}
            >
              {words}
            </Choice>
          ))}
        </fieldset>
        <label className="block">
          <span className="mb-1 block text-dim">Main reason, if you like</span>
          <select name="reason" defaultValue={newest?.reason ?? ""} className={FIELD}>
            <option value="">None</option>
            {Object.entries(REASON).map(([value, words]) => (
              <option key={value} value={value}>
                {words}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="mb-1 block text-dim">
            A note for yourself. It stays on this computer and never goes to an AI.
          </span>
          <textarea
            name="note"
            rows={2}
            maxLength={most}
            defaultValue={newest?.note ?? ""}
            className={FIELD}
          />
        </label>
        <SubmitButton pendingText="Storing">Store</SubmitButton>
      </form>
      {older.length > 0 && (
        <details className="mt-4">
          <summary className="cursor-pointer text-dim hover:text-accent">
            What you said before
          </summary>
          <ul className="mt-2 space-y-2">
            {older.map((one) => (
              <li key={one.made_at}>
                <Time at={one.made_at} />: {OPINION[one.opinion]}
                {one.reason && `. ${REASON[one.reason]}`}
                {one.note && (
                  <span className="block whitespace-pre-wrap text-dim">
                    <bdi>{one.note}</bdi>
                  </span>
                )}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

function EndIt({ id, most, failed }: { id: number; most: number; failed: boolean }) {
  async function end(form: FormData) {
    "use server";
    const answer = await endIdea(id, String(form.get("reason") ?? ""));
    back(id, "end", answer.ok && answer.data.why_not === null);
  }
  return (
    <section id="end" aria-label="End it yourself" className={BOX}>
      {failed && <NotStored />}
      <details open={failed}>
        <summary className="cursor-pointer font-semibold hover:text-accent">
          End this idea yourself
        </summary>
        <form action={end} className="mt-3 max-w-[72ch] space-y-3">
          <label className="block">
            <span className="mb-1 block text-dim">
              Why? This also stays on this computer and never goes to an AI.
            </span>
            <textarea
              name="reason"
              rows={2}
              required
              maxLength={most}
              className={FIELD}
            />
          </label>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <SubmitButton pendingText="Ending">End the idea</SubmitButton>
            <p className="text-dim">
              This cannot be undone. The card and its result stay.
            </p>
          </div>
        </form>
      </details>
    </section>
  );
}
