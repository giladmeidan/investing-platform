import Link from "next/link";
import { day } from "../lib/figures";
import { FAILED, REPORT, type TextState } from "../lib/reports";

/** The reports that can be read inside the app, and what is wrong with the others. */
export function Reports({ ticker, texts }: { ticker: string; texts: TextState[] }) {
  return (
    <section
      aria-label="Read the reports"
      className="border-t border-line px-4 py-5 sm:px-6"
    >
      <h2 className="mb-2 text-sm font-semibold">Read the reports</h2>
      {texts.length === 0 ? (
        <p className="text-sm text-dim">Not read yet. Refresh reads them.</p>
      ) : (
        <ul className="space-y-2 text-sm">
          {texts.map((text) => (
            <li key={text.which}>
              {text.shown ? (
                <>
                  <Link
                    href={`/companies/${encodeURIComponent(ticker)}/reports/${text.which}`}
                    className="underline decoration-faint underline-offset-4 hover:decoration-accent"
                  >
                    {REPORT[text.which]}
                  </Link>
                  <span className="text-dim">
                    , {text.shown.form}
                    {text.shown.period_end &&
                      ` for the period to ${day(text.shown.period_end)}`}
                  </span>
                </>
              ) : (
                <span className="text-dim">
                  {REPORT[text.which]}:{" "}
                  {text.last_try || !text.readable ? "" : "not read yet"}
                </span>
              )}
              <Trouble text={text} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** Why the newest report is not the one that can be read, if so. */
export function Trouble({ text }: { text: TextState }) {
  const { newest, shown, last_try: last } = text;
  if (shown?.url === newest.url && !last?.problem) return null;
  const its = `the ${newest.form} filed ${day(newest.filed_on)}`;
  if (!text.readable) {
    return (
      <span className="block text-dim">
        This app cannot read the text of form {newest.form}. The original is in the list
        of latest reports.
      </span>
    );
  }
  if (last?.problem) {
    return (
      <span role="status" className="block text-bad">
        Reading {its} failed. {FAILED[last.problem]}
        {shown && " What you can read is from before."}
      </span>
    );
  }
  return shown && <span className="block text-dim">Not read yet: {its}.</span>;
}
