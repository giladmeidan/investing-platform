import { day } from "../lib/figures";
import { PART, REPORT } from "../lib/reports";
import { type AnySource, sourceName } from "../lib/sources";

const LINK = "underline decoration-faint underline-offset-4 hover:decoration-accent";

/** What a sentence rests on. Its text is from outside, so it is only ever shown as text. */
export function Sources({
  sources,
  quotes = [],
}: {
  sources: AnySource[];
  quotes?: string[];
}) {
  if (sources.length === 0) return null;
  return (
    <details className="mt-0.5 text-sm">
      <summary className="cursor-pointer font-mono text-xs text-dim hover:text-accent">
        {sources.length === 1 ? "Source" : "Sources"}:{" "}
        {[...new Set(sources.map(sourceName))].join(", ")}
      </summary>
      <div className="mt-2 space-y-3 border-l border-line pl-3">
        <Quotes quotes={quotes} />
        <ul className="space-y-3">
          {sources.map((source) => (
            <li key={source.name}>
              <SourceText source={source} />
            </li>
          ))}
        </ul>
      </div>
    </details>
  );
}

function SourceText({ source }: { source: AnySource }) {
  if (source.kind === "figure") {
    const { report } = source;
    return (
      <p>
        {source.name}: <span className="font-mono">{source.shown}</span>
        <span className="block text-dim">
          {day(source.start)} to {day(source.end)}, from{" "}
          <a href={report.url} target="_blank" rel="noreferrer" className={LINK}>
            the {report.form} filed {day(report.filed_on)}
          </a>
        </span>
        {source.calculated && <span className="block">{source.calculated}</span>}
      </p>
    );
  }
  return (
    <>
      <p className="text-dim">
        {source.kind === "announcement"
          ? `Announcement, form ${source.form}, filed ${day(source.filed_on)}`
          : `${REPORT[source.which]}, ${PART[source.part]}`}
        , passage {source.number}.{" "}
        <a href={source.url} target="_blank" rel="noreferrer" className={LINK}>
          Open the original
        </a>
      </p>
      {source.passage_kind === "table" ? (
        <pre
          tabIndex={0}
          className="mt-1 max-h-80 overflow-auto font-mono text-xs leading-relaxed"
        >
          {source.text}
        </pre>
      ) : (
        <p className="mt-1 wrap-anywhere text-ink/90">
          <bdi>{source.text}</bdi>
        </p>
      )}
    </>
  );
}

/** The words of the source that decided. */
export function Quotes({ quotes }: { quotes: string[] }) {
  if (quotes.length === 0) return null;
  return (
    <p className="wrap-anywhere text-dim">
      The words that decided:{" "}
      {quotes.map((quote, at) => (
        <span key={quote}>
          {at > 0 && ", "}
          <q>
            <bdi>{quote}</bdi>
          </q>
        </span>
      ))}
    </p>
  );
}
