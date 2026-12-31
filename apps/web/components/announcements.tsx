import Link from "next/link";
import type { ReactNode } from "react";
import {
  type AnnouncementDocument,
  type AnnouncementList,
  type AnnouncementPage,
  type AnnouncementRow,
  FAILED,
  kindOf,
  nameOf,
  WHY_NOT,
} from "../lib/announcements";
import { day } from "../lib/figures";
import { Failed } from "./failed";
import { PassageRow } from "./report-text";
import { Time } from "./time";

const LINK = "underline decoration-faint underline-offset-4 hover:decoration-accent";

/** What the company announced, newest first. Titles are its own words, shown as text. */
export function Announcements(props: { ticker: string; list: AnnouncementList }) {
  const { ticker, list } = props;
  const { reading, since_report: since, earlier, last_report: last } = list;
  const waiting = [...since, ...earlier].filter((row) => row.state === "waiting").length;
  return (
    <section aria-label="Announcements" className="border-t border-line">
      <h2 className="px-4 pt-5 pb-2 text-sm font-semibold sm:px-6">
        Announcements
        <span className="ml-3 font-normal text-dim">
          {reading?.read_at ? (
            <>
              From the SEC, read <Time at={reading.read_at} />
            </>
          ) : (
            "Not read yet"
          )}
        </span>
      </h2>
      {reading?.problem && (
        <Failed what="announcements refresh" reading={reading}>
          {FAILED[reading.problem]}
        </Failed>
      )}
      <div className="max-w-[84ch] space-y-4 px-4 pt-1 pb-5 text-sm sm:px-6">
        {reading?.read_at ? (
          <>
            <Since since={since} last={last} days={list.days} />
            <Rows ticker={ticker} rows={since} />
            {earlier.length > 0 && (
              <details>
                <summary className="cursor-pointer text-dim hover:text-ink">
                  {earlier.length} earlier, of the last {list.days} days
                </summary>
                <div className="pt-3">
                  <Rows ticker={ticker} rows={earlier} />
                </div>
              </details>
            )}
            {waiting > 0 && (
              <p className="text-dim">
                The text of {waiting} is not read yet. Refresh or the daily run goes on
                with them.
              </p>
            )}
          </>
        ) : (
          <p className="text-dim">
            {reading?.problem
              ? "No announcements were read yet."
              : "Refresh reads them. The first time takes up to a minute."}
          </p>
        )}
      </div>
    </section>
  );
}

function Since(props: {
  since: AnnouncementRow[];
  last: AnnouncementList["last_report"];
  days: number;
}) {
  const { since, last, days } = props;
  if (!last)
    return (
      <p className="text-dim">
        {since.length === 0
          ? `Nothing in the last ${days} days.`
          : `Of the last ${days} days.`}
      </p>
    );
  const report = `the last report, the ${last.form} filed ${day(last.filed_on)}`;
  return (
    <p className="text-dim">
      {since.length === 0 ? `Nothing since ${report}.` : `Since ${report}:`}
    </p>
  );
}

function Rows({ ticker, rows }: { ticker: string; rows: AnnouncementRow[] }) {
  if (rows.length === 0) return null;
  return (
    <ul className="space-y-3 wrap-anywhere">
      {rows.map((row) => (
        <li key={row.number} className="sm:flex sm:gap-4">
          <span className="block w-24 shrink-0 text-dim">{day(row.filed_on)}</span>
          <div className="min-w-0">
            {row.state === "read" || row.state === "partly" ? (
              <Link
                href={`/companies/${encodeURIComponent(ticker)}/announcements/${row.number}`}
                className={LINK}
              >
                <Title row={row} />
              </Link>
            ) : (
              <Title row={row} />
            )}
            <span className="block text-xs text-dim">
              {row.title && `${kindOf(row)}. `}
              {STATE[row.state]}
              {row.state === "waiting" && row.problem && "The last try did not work. "}
              <a href={row.url} target="_blank" rel="noreferrer" className={LINK}>
                Original {row.form}
              </a>
            </span>
          </div>
        </li>
      ))}
    </ul>
  );
}

const STATE: Record<AnnouncementRow["state"], string> = {
  read: "",
  partly: "Some of its text is not readable here. ",
  unreadable: "Text not readable. ",
  waiting: "Text not read yet. ",
  failed: "Text not readable: the SEC did not give a page of it that could be used. ",
};

/** The first headline in its text. Without one, what the form says that it is about. */
function Title({ row }: { row: AnnouncementRow }) {
  return row.title ? <bdi>{row.title}</bdi> : <>{kindOf(row)}</>;
}

/** One announcement. All of the text is the company's own words: outside text. */
export function AnnouncementText(props: {
  page: AnnouncementPage;
  linkTo: (position: number) => string;
}) {
  const { announcement: row, documents, document: chosen, passages } = props.page;
  const shown = documents.find((one) => one.position === chosen);
  return (
    <>
      <div className="max-w-[84ch] px-4 pt-4 text-sm sm:px-6">
        {row.title && (
          <h2 className="pb-2 text-lg font-semibold wrap-anywhere">
            <bdi>{row.title}</bdi>
          </h2>
        )}
        <p className="text-dim">
          {kindOf(row)}. Form {row.form}, filed {day(row.filed_on)}.{" "}
          {props.page.read_at && (
            <>
              Read from the SEC <Time at={props.page.read_at} />.{" "}
            </>
          )}
          <a href={row.url} target="_blank" rel="noreferrer" className={LINK}>
            Open the original
          </a>
          . Attachments other than exhibits 99, such as contracts, are only there.
        </p>
      </div>
      {documents.length > 0 ? (
        <nav
          aria-label="Pages of the announcement"
          className="flex flex-wrap gap-2 px-4 py-4 text-sm sm:px-6"
        >
          {documents.map((one) => (
            <Link
              key={one.position}
              href={props.linkTo(one.position)}
              aria-current={one.position === chosen || undefined}
              className="rounded-sm border border-line px-3 py-1 hover:border-dim aria-[current=true]:border-accent aria-[current=true]:bg-raised"
            >
              {nameOf(one)}
              {(one.why_not || one.in_pictures) && (
                <span className="ml-2 text-xs text-dim">
                  {one.why_not ? "not readable" : "partly read"}
                </span>
              )}
            </Link>
          ))}
        </nav>
      ) : (
        <Note>
          {row.state === "failed"
            ? "Text not readable: the SEC did not give a page of it that could be used."
            : "Its text is not read yet. Refresh on the company's page reads it."}
        </Note>
      )}
      {shown && (
        <article aria-label={nameOf(shown)} className="border-t border-line pt-3 pb-10">
          <Head document={shown} />
          {passages.map((passage) => (
            <PassageRow key={passage.number} passage={passage} />
          ))}
        </article>
      )}
    </>
  );
}

function Head({ document }: { document: AnnouncementDocument }) {
  const { why_not: whyNot, pictures, in_pictures: inPictures, url } = document;
  if (whyNot) {
    return (
      <Note>
        <strong className="font-semibold text-ink">Text not readable.</strong>{" "}
        {WHY_NOT[whyNot]}{" "}
        <a href={url} target="_blank" rel="noreferrer" className={LINK}>
          Look in the original
        </a>
        .
      </Note>
    );
  }
  return (
    <Note>
      {inPictures && (
        <>
          <strong className="font-semibold text-ink">
            Most of this page is not read: its words are in pictures.
          </strong>{" "}
          <a href={url} target="_blank" rel="noreferrer" className={LINK}>
            Look in the original
          </a>
          .{" "}
        </>
      )}
      The number beside each passage opens it in the original.
      {pictures > 0 &&
        ` ${pictures === 1 ? "1 picture" : `${pictures} pictures`} on this page ${pictures === 1 ? "is" : "are"} not read.`}
    </Note>
  );
}

function Note({ children }: { children: ReactNode }) {
  return <p className="max-w-[84ch] px-4 py-3 text-sm text-dim sm:px-6">{children}</p>;
}
