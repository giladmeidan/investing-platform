import Link from "next/link";
import { day } from "../lib/figures";
import { PART, type Part, type Passage, type TextPage } from "../lib/reports";
import { Trouble } from "./reports";
import { Time } from "./time";

const LINK = "underline decoration-faint underline-offset-4 hover:decoration-accent";

/** One part of a report. All of it is the company's own words: outside text, shown as text. */
export function ReportText(props: {
  page: TextPage;
  linkTo: (part: Part["name"]) => string;
}) {
  const { text, parts, part: chosen, passages } = props.page;
  if (!text?.shown) return null;
  const { shown, read_at: readAt } = text;
  const part = parts.find((one) => one.name === chosen);
  return (
    <>
      <div className="px-4 pt-4 text-sm text-dim sm:px-6">
        <p>
          Form {shown.form}
          {shown.period_end && ` for the period to ${day(shown.period_end)}`}, filed{" "}
          {day(shown.filed_on)}.{" "}
          {readAt && (
            <>
              Read from the SEC <Time at={readAt} />.{" "}
            </>
          )}
          <a href={shown.url} target="_blank" rel="noreferrer" className={LINK}>
            Open the original
          </a>
        </p>
        <Trouble text={text} />
      </div>
      <nav
        aria-label="Parts of the report"
        className="flex flex-wrap gap-2 px-4 py-4 text-sm sm:px-6"
      >
        {parts.map((one) => (
          <Link
            key={one.name}
            href={props.linkTo(one.name)}
            aria-current={one.name === chosen || undefined}
            className="rounded-sm border border-line px-3 py-1 hover:border-dim aria-[current=true]:border-accent aria-[current=true]:bg-raised"
          >
            {PART[one.name]}
            {one.state !== "found" && (
              <span className="ml-2 text-xs text-dim">
                {one.state === "not_found" ? "not found" : "elsewhere"}
              </span>
            )}
          </Link>
        ))}
      </nav>
      {part && (
        <article aria-label={PART[part.name]} className="border-t border-line pb-10">
          <PartHead part={part} original={shown.url} />
          {passages.map((passage) => (
            <PassageRow key={passage.number} passage={passage} />
          ))}
        </article>
      )}
    </>
  );
}

function PartHead({ part, original }: { part: Part; original: string }) {
  if (part.state === "not_found") {
    return (
      <p className="max-w-[68ch] px-4 py-5 sm:px-6">
        <strong className="font-semibold">Not found.</strong> This app could not tell for
        certain where this part begins and ends in the report, so it shows nothing rather
        than the wrong text.{" "}
        <a href={original} target="_blank" rel="noreferrer" className={LINK}>
          Look in the original
        </a>
        .
      </p>
    );
  }
  return (
    <header className="max-w-[80ch] px-4 pt-5 pb-3 sm:px-6">
      <h2 className="text-lg font-semibold wrap-anywhere">
        <bdi>{part.heading}</bdi>
      </h2>
      {part.state === "elsewhere" ? (
        <p className="mt-1 text-sm text-accent">
          Here the report only says where this part&apos;s text is. The app does not
          follow that.
        </p>
      ) : (
        <p className="mt-1 text-sm text-dim">
          {part.passages} passages. The number beside each one opens it in the original.
        </p>
      )}
    </header>
  );
}

/** One passage, with its number, which opens it in the original. */
export function PassageRow({ passage }: { passage: Passage }) {
  const { number, kind, text, url } = passage;
  return (
    <div
      id={`p${number}`}
      className="flex max-w-[84ch] gap-3 px-4 py-1.5 sm:gap-4 sm:px-6"
    >
      <a
        href={url}
        target="_blank"
        rel="noreferrer"
        aria-label={`Passage ${number} in the original`}
        className="w-9 shrink-0 pt-1 text-right font-mono text-xs text-dim hover:text-accent"
      >
        {number}
      </a>
      {kind === "table" ? (
        <pre
          tabIndex={0}
          className="min-w-0 overflow-x-auto border-l border-line pl-3 font-mono text-xs leading-relaxed"
        >
          {text}
        </pre>
      ) : kind === "heading" ? (
        <h3 className="min-w-0 pt-2 font-semibold wrap-anywhere">
          <bdi>{text}</bdi>
        </h3>
      ) : (
        <p className="min-w-0 leading-relaxed wrap-anywhere text-ink/90">
          <bdi>{text}</bdi>
        </p>
      )}
    </div>
  );
}
