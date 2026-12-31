import Link from "next/link";
import type { ReactNode } from "react";
import { kindOf } from "../lib/announcements";
import { day } from "../lib/figures";
import { FINDING, sentences } from "../lib/file";
import { statusEveryMs } from "../lib/settings";
import { callCost } from "../lib/spending";
import {
  changeOf,
  type Close,
  closeValue,
  covers,
  type Note,
  type NoteText,
  type TodayPage,
  whoWrote,
  whyNoText,
} from "../lib/today";
import { Retry } from "./retry";
import { LINK, Quotes, Sources } from "./sources";
import { Time } from "./time";

const PART = "border-b border-line px-4 py-5 sm:px-6";
const companyOf = (ticker: string) => `/companies/${encodeURIComponent(ticker)}`;

/** The daily note: what changed on the owner's list, before anything else. */
export function Today({ page }: { page: TodayPage }) {
  const { note, newest } = page;
  if (!note) {
    return (
      <div className="max-w-[68ch] space-y-3 px-4 py-6 sm:px-6">
        {newest ? (
          <p>
            There is no note for that day.{" "}
            <Link href="/today" className={LINK}>
              Open the newest
            </Link>
          </p>
        ) : (
          <>
            <p>There is no daily note yet.</p>
            <p className="text-sm text-dim">
              A daily run makes it after each day with trading: prices, reports and
              announcements of your companies, with a short text on top. The switch for
              daily runs is on{" "}
              <Link href="/activity" className={LINK}>
                Floor activity
              </Link>
              .
            </p>
          </>
        )}
        <Days page={page} />
      </div>
    );
  }
  return (
    <>
      <div className="space-y-1 border-b border-line px-4 py-4 text-sm sm:px-6">
        <h2 className="text-lg font-semibold">Note for {day(note.day)}</h2>
        <p className="text-dim">
          {covers(note)} Made <Time at={note.made_at} />
          {note.late && ", later than usual"}.
        </p>
        {note.day !== newest ? (
          <p role="status">
            <strong className="font-semibold text-accent">An older note.</strong>{" "}
            <Link href="/today" className={LINK}>
              Open the newest
            </Link>
          </p>
        ) : (
          page.old && (
            <p role="status">
              <strong className="font-semibold text-accent">This note is old.</strong> No
              newer one was made. See the daily runs on{" "}
              <Link href="/activity" className={LINK}>
                Floor activity
              </Link>
              .
            </p>
          )
        )}
      </div>
      <Text note={note} />
      <News note={note} />
      <Markets note={note} />
      <Moves note={note} />
      <About page={page} note={note} />
      {note.state === "writing" && <Retry everyMs={statusEveryMs()} />}
    </>
  );
}

/** The editor's sentences are a model's, and their sources are outside text. */
function Text({ note }: { note: Note }) {
  const { refused } = note;
  return (
    <section aria-label="In short" className={PART}>
      <h3 className="mb-3 font-semibold">In short</h3>
      {note.state === "writing" ? (
        <p role="status" className="text-sm">
          <strong className="font-semibold text-accent">Being written.</strong> The list
          below is complete.
        </p>
      ) : note.sentences.length === 0 ? (
        <p className="max-w-[72ch] text-sm">{whyNoText(note)}</p>
      ) : (
        <ul className="space-y-3">
          {note.sentences.map((one) => (
            <li
              key={`${one.ticker} ${one.text}`}
              className="max-w-[72ch] leading-relaxed"
            >
              <Ticker ticker={one.ticker} /> <bdi>{one.text}</bdi>
              <Sources sources={one.sources} quotes={one.quotes} />
            </li>
          ))}
        </ul>
      )}
      {refused.length > 0 && <Refused refused={refused} />}
    </section>
  );
}

/** Not part of the note, so it is folded and dimmed. */
function Refused({ refused }: { refused: NoteText[] }) {
  return (
    <details className="mt-4 max-w-[72ch] text-sm">
      <summary className="cursor-pointer text-dim hover:text-accent">
        {sentences(refused.length)} taken out by the checks
      </summary>
      <p className="mt-2 text-dim">
        Do not rely on these. They are here so that you can judge the checks.
      </p>
      <ul className="mt-2 space-y-3 border-l border-line pl-3">
        {refused.map((one) => (
          <li key={`${one.ticker} ${one.text}`}>
            <p className="text-dim">
              <Ticker ticker={one.ticker} />{" "}
              <s>
                <bdi>{one.text}</bdi>
              </s>
            </p>
            <p>
              <strong className="font-semibold">
                {FINDING[one.finding ?? "no_answer"]}.
              </strong>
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

function News({ note }: { note: Note }) {
  const { reports, announcements, unread, no_filings: noFilings } = note;
  return (
    <section aria-label="Reports and announcements" className={PART}>
      <h3 className="mb-3 font-semibold">Reports and announcements</h3>
      {reports.length + announcements.length === 0 && (
        <p className="text-sm text-dim">None that this note could find.</p>
      )}
      <ul className="max-w-[84ch] space-y-3 text-sm wrap-anywhere">
        {reports.map(({ report, ticker, name }) => (
          <Item key={report.url} ticker={ticker}>
            <Link href={companyOf(ticker)} className={LINK}>
              New report of {name}
            </Link>
            <Small>
              Filed {day(report.filed_on)}.{" "}
              <Outside href={report.url}>Original {report.form}</Outside>
            </Small>
          </Item>
        ))}
        {announcements.map(({ announcement: row, ticker }) => (
          <Item key={`${ticker} ${row.number}`} ticker={ticker}>
            {row.state === "read" || row.state === "partly" ? (
              <Link
                href={`${companyOf(ticker)}/announcements/${row.number}`}
                className={LINK}
              >
                {row.title ? <bdi>{row.title}</bdi> : kindOf(row)}
              </Link>
            ) : row.title ? (
              <bdi>{row.title}</bdi>
            ) : (
              kindOf(row)
            )}
            <Small>
              {row.title && `${kindOf(row)}. `}Filed {day(row.filed_on)}.{" "}
              {TEXT[row.state]}
              <Outside href={row.url}>Original {row.form}</Outside>
            </Small>
          </Item>
        ))}
      </ul>
      {unread.length > 0 && (
        <p role="status" className="mt-4 max-w-[80ch] text-sm">
          <strong className="font-semibold text-accent">Something may be missing.</strong>{" "}
          The SEC did not give the filings of {unread.join(", ")} in that run. What is
          found later comes into the next note.
        </p>
      )}
      {noFilings.length > 0 && (
        <p className="mt-4 max-w-[80ch] text-sm text-dim">
          Not looked at: {noFilings.join(", ")}. This app reads only what is filed with
          the SEC.
        </p>
      )}
    </section>
  );
}

const TEXT = {
  read: "",
  partly: "Some of its text is not readable here. ",
  unreadable: "Text not readable. ",
  waiting: "Text not read yet. ",
  failed: "Text not readable. ",
};

function Markets({ note }: { note: Note }) {
  const closes = note.dollar ? [...note.indexes, note.dollar] : note.indexes;
  return (
    <section aria-label="Markets" className={PART}>
      <h3 className="mb-3 font-semibold">Markets</h3>
      <dl className="flex flex-wrap gap-x-10 gap-y-4 text-sm">
        {closes.map((one) => (
          <div key={one.name}>
            <dt className="text-xs text-dim">
              {one.name === "US dollar" ? "One US dollar" : one.name}
            </dt>
            <dd>
              {one.value !== null && (
                <span className="font-mono text-base">{closeValue(one)}</span>
              )}
              <span className={one.state === "missing" ? "block text-accent" : "block"}>
                {changeOf(one)}
              </span>
              {one.day && (
                <span className="block text-xs text-dim">
                  {one.name === "US dollar" ? "rate" : "close"} of {day(one.day)}
                  {one.source && `, ${one.source}`}
                </span>
              )}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

const CELL = "px-3 py-1.5 align-top first:pl-4 last:pr-4 sm:first:pl-6 sm:last:pr-6";

function Moves({ note }: { note: Note }) {
  const { moves, more_moves: more, without_close: same, unpriced } = note;
  return (
    <section aria-label="Largest moves" className="border-b border-line pb-5">
      <h3 className="px-4 pt-5 pb-3 font-semibold sm:px-6">Largest moves on your list</h3>
      {moves.length > 0 && (
        <table className="w-full text-sm sm:w-auto sm:min-w-[36rem]">
          <thead className="border-y border-line bg-panel text-xs text-dim">
            <tr>
              <th scope="col" className={`${CELL} text-left font-medium`}>
                Company
              </th>
              <th scope="col" className={`${CELL} text-right font-medium`}>
                Close
              </th>
              <th scope="col" className={`${CELL} text-right font-medium`}>
                Change
              </th>
            </tr>
          </thead>
          <tbody>
            {moves.map((one) => (
              <Move key={one.ticker} close={one} />
            ))}
          </tbody>
        </table>
      )}
      <div className="max-w-[80ch] space-y-1 px-4 pt-3 text-sm text-dim sm:px-6">
        {moves.length === 0 && <p>No company has a new close to compare.</p>}
        {more > 0 && <p>{more === 1 ? "1 company" : `${more} companies`} moved less.</p>}
        {same.length > 0 && <p>No new close: {same.join(", ")}.</p>}
        {unpriced.length > 0 && (
          <p className="text-accent">No price to compare: {unpriced.join(", ")}.</p>
        )}
        <p>
          Calculated by this app from the two closes. This app does not say why a price
          moved: it cannot know.
        </p>
      </div>
    </section>
  );
}

function Move({ close }: { close: Close }) {
  return (
    <tr className="border-b border-line">
      <th scope="row" className={`${CELL} text-left font-normal`}>
        <Ticker ticker={close.ticker ?? ""} />
        <Small>{close.name}</Small>
      </th>
      <td className={`${CELL} text-right`}>
        <span className="font-mono whitespace-nowrap">{closeValue(close)}</span>
        <Small>{close.day && day(close.day)}</Small>
      </td>
      <td className={`${CELL} text-right`}>{changeOf(close)}</td>
    </tr>
  );
}

function About({ page, note }: { page: TodayPage; note: Note }) {
  return (
    <section
      aria-label="How this note was made"
      className="space-y-2 px-4 py-5 text-sm sm:px-6"
    >
      <h3 className="font-semibold">How this note was made</h3>
      <div className="max-w-[80ch] space-y-2 text-dim">
        <p>
          Code made the list.{" "}
          {note.writer ? (
            <>
              AI wrote &quot;In short&quot; from the text of the announcements and the
              figures of the reports, without seeing any price. Code checked each
              sentence, and a second model compared it with its source. It can still miss
              a mistake. Written with{" "}
              <span className="font-mono text-xs">{note.writer}</span>, checked with{" "}
              <span className="font-mono text-xs">{note.checker}</span>, version{" "}
              {note.prompts} of our questions, answered by {note.answered_by}.
            </>
          ) : (
            whoWrote(note)
          )}{" "}
          It cost {callCost(note.cost)}.
        </p>
        {note.cut && (
          <p className="text-accent">
            The announcements were too long to read in full. The editor got the beginning
            of each.
          </p>
        )}
        {note.left_out > 0 && (
          <p>
            {sentences(note.left_out)} of the editor{" "}
            {note.left_out === 1 ? "was" : "were"} thrown away, because no company with
            news could be found for it.
          </p>
        )}
        {note.withheld > 0 && (
          <p className="text-accent">
            {note.withheld === 1
              ? "1 passage was not given to the models, because it reads"
              : `${note.withheld} passages were not given to the models, because they read`}{" "}
            like instructions to a machine.
          </p>
        )}
      </div>
      <Days page={page} />
    </section>
  );
}

function Days({ page }: { page: TodayPage }) {
  const { days, note, more } = page;
  if (days.length < (note ? 2 : 1)) return null;
  return (
    <details className="text-sm">
      <summary className="cursor-pointer text-dim hover:text-accent">
        {more > 0 ? `The last ${days.length} notes` : `All ${days.length} notes`}
      </summary>
      <ul className="mt-2 flex max-w-[84ch] flex-wrap gap-x-5 gap-y-1">
        {days.map((one) => (
          <li key={one}>
            <Link
              href={`/today?day=${one}`}
              aria-current={one === note?.day || undefined}
              className={`${LINK} aria-[current=true]:text-accent`}
            >
              {day(one)}
            </Link>
          </li>
        ))}
      </ul>
    </details>
  );
}

const Ticker = ({ ticker }: { ticker: string }) => (
  <Link href={companyOf(ticker)} className={`${LINK} font-mono text-xs`}>
    {ticker}
  </Link>
);

const Item = ({ ticker, children }: { ticker: string; children: ReactNode }) => (
  <li className="sm:flex sm:gap-4">
    <span className="block w-20 shrink-0">
      <Ticker ticker={ticker} />
    </span>
    <div className="min-w-0">{children}</div>
  </li>
);

const Small = ({ children }: { children: ReactNode }) => (
  <span className="block text-xs text-dim">{children}</span>
);

const Outside = ({ href, children }: { href: string; children: ReactNode }) => (
  <a href={href} target="_blank" rel="noreferrer" className={LINK}>
    {children}
  </a>
);
