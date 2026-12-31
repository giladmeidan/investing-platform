import { revalidatePath } from "next/cache";
import Link from "next/link";
import { redirect } from "next/navigation";
import { writeFile } from "../lib/api";
import { day } from "../lib/figures";
import {
  buttonText,
  checkCounts,
  type CompanyFile,
  type FilePage,
  type Finding,
  FINDING,
  progress,
  type Run,
  SECTION,
  type Sentence,
  sentences,
  type Source,
  sourceName,
} from "../lib/file";
import { PART, REPORT } from "../lib/reports";
import { statusEveryMs } from "../lib/settings";
import { callCost, dollars } from "../lib/spending";
import { SubmitButton } from "./refresh";
import { Retry } from "./retry";
import { Time } from "./time";

const LINK = "underline decoration-faint underline-offset-4 hover:decoration-accent";
const fileOf = (ticker: string) => `/companies/${encodeURIComponent(ticker)}/file`;

/** On the company's page: is there a file, and the way to it. */
export function FilePanel({ page }: { page: FilePage }) {
  const { file } = page;
  return (
    <section
      aria-label="Company file"
      className="border-b border-line px-4 py-5 text-sm sm:px-6"
    >
      <h2 className="mb-2 font-semibold">Company file</h2>
      {file && (
        <p className="mb-3">
          <Link href={fileOf(page.ticker)} className={LINK}>
            Read the file
          </Link>
          <span className="text-dim">
            , written <Time at={file.made_at} />,{" "}
            {file.checker ? "fact-checked" : "not fact-checked"}
          </span>
        </p>
      )}
      <Writing page={page} />
    </section>
  );
}

/** The button, and how the last run stands. */
export function Writing({ page, failed }: { page: FilePage; failed?: boolean }) {
  const { ticker, run, file, why_not: whyNot } = page;
  async function write() {
    "use server";
    const answer = await writeFile(ticker);
    revalidatePath("/companies", "layout");
    redirect(`${fileOf(ticker)}${answer.ok ? "" : "?write=failed"}`);
  }
  if (run?.state === "running") {
    return (
      <div role="status">
        <p>
          <strong className="font-semibold text-accent">Being written.</strong>{" "}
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
      {run && <Ended run={run} hasFile={file !== null} />}
      {whyNot ? (
        <p className="max-w-[80ch] text-dim">
          <strong className="font-semibold text-ink">
            {file ? "It cannot be written again now." : "No file."}
          </strong>{" "}
          {whyNot}
        </p>
      ) : (
        <form action={write} className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <SubmitButton pendingText="Starting">{buttonText(page)}</SubmitButton>
          <p className="text-dim">
            AI reads the main parts of the latest reports, writes it and checks each
            sentence. It takes a few minutes and costs {dollars(page.one_run_limit)} at
            most.
          </p>
        </form>
      )}
    </div>
  );
}

function Ended({ run, hasFile }: { run: Run; hasFile: boolean }) {
  if (run.state === "done") return null;
  return (
    <p role="status" className="max-w-[80ch]">
      <strong className="font-semibold text-bad">
        The writing of <Time at={run.started_at} />{" "}
        {run.state === "interrupted" ? "was interrupted." : "stopped."}
      </strong>{" "}
      {run.state === "interrupted" ? "The app stopped in the middle of it." : run.why}{" "}
      {run.goes_on && "Going on pays for no finished step again. "}
      {hasFile && "The last good file stays. "}
      <span className="text-dim">So far it cost {callCost(run.cost)}.</span>
    </p>
  );
}

/** The file itself. Its sentences are a model's, and their sources are outside text. */
export function FileText({ page, file }: { page: FilePage; file: CompanyFile }) {
  const newest = page.versions[0]?.id === file.id;
  return (
    <>
      <div className="space-y-2 border-b border-line px-4 py-4 text-sm sm:px-6">
        <CheckResult file={file} />
        {!newest && (
          <p role="status">
            <strong className="font-semibold text-accent">An older version.</strong>{" "}
            <Link href={fileOf(page.ticker)} className={LINK}>
              Open the newest
            </Link>
          </p>
        )}
        {newest && file.newer_reports && (
          <p role="status">
            <strong className="font-semibold text-accent">
              A newer report is there.
            </strong>{" "}
            This file does not know it yet.
          </p>
        )}
        <p className="text-dim">
          {file.left_out === 0
            ? "The check by code left no sentence out."
            : `${sentences(file.left_out)} ${file.left_out === 1 ? "was" : "were"} left out${file.checker ? " before that" : ""}, because a source was missing, the text was not usable, or code found advice in it.`}
        </p>
      </div>
      {file.sections.map((section) => (
        <section
          key={section.name}
          aria-label={SECTION[section.name]}
          className="border-b border-line px-4 py-5 sm:px-6"
        >
          <h2 className="mb-3 text-lg font-semibold">{SECTION[section.name]}</h2>
          {section.sentences.length === 0 ? (
            <p className="max-w-[68ch] text-sm text-dim">
              Nothing here. The reports&apos; parts gave nothing for it that passed the
              check.
            </p>
          ) : (
            <ul className="space-y-3">
              {section.sentences.map((sentence) => (
                <Row key={sentence.text} sentence={sentence} />
              ))}
            </ul>
          )}
        </section>
      ))}
      <Removed file={file} />
      <About page={page} file={file} />
    </>
  );
}

/** What was checked, and by whom. Never "checked" when the checker did not read it. */
function CheckResult({ file }: { file: CompanyFile }) {
  if (!file.checker) {
    return (
      <p>
        <strong className="font-semibold text-accent">Not fact-checked.</strong> This
        version is from before the fact checker. Code checked that each number, currency
        and year stands in the source, and nobody checked that each sentence says what its
        source means. Writing it again checks it.
      </p>
    );
  }
  const { read, stood, corrected, removed, byCode, early } = checkCounts(file);
  return (
    <p className="max-w-[80ch]">
      <strong className="font-semibold text-accent">Fact-checked by AI.</strong> A second
      model compared {sentences(read)} with the passages behind them. {stood} stood as
      written.
      {early > 0 && ` Code had refused a number or a period in ${early} more.`} The
      analyst had one try to correct what did not stand:{" "}
      {corrected === 0 ? "none" : corrected}{" "}
      {corrected === 1 || corrected === 0 ? "was" : "were"} corrected, and{" "}
      {removed === 0 ? (
        "none was"
      ) : (
        <a href="#removed" className={LINK}>
          {removed} {removed === 1 ? "was" : "were"}
        </a>
      )}{" "}
      taken out.
      {byCode > 0 &&
        ` ${sentences(byCode)} with only our own figures ${byCode === 1 ? "was" : "were"} checked by code.`}{" "}
      <span className="text-dim">It can still miss a mistake.</span>
    </p>
  );
}

/** What did not stand after one correction. Not part of the file, so it stands apart and is dimmed. */
function Removed({ file }: { file: CompanyFile }) {
  if (file.removed.length === 0) return null;
  return (
    <section
      id="removed"
      aria-label="Taken out after the check"
      className="border-b border-line px-4 py-5 sm:px-6"
    >
      <h2 className="mb-1 text-lg font-semibold">Taken out after the check</h2>
      <p className="mb-3 max-w-[72ch] text-sm text-dim">
        Do not rely on these. They are here so that you can judge the check.
      </p>
      <ul className="space-y-4">
        {file.removed.map((finding) => (
          <li
            key={`${finding.section} ${finding.text}`}
            className="max-w-[72ch] text-sm leading-relaxed"
          >
            <p className="text-dim">
              <s>
                <bdi>{finding.text}</bdi>
              </s>{" "}
              ({SECTION[finding.section]})
            </p>
            <Why finding={finding} />
            <Second finding={finding} />
            <Sources sources={finding.sources} />
          </li>
        ))}
      </ul>
    </section>
  );
}

/** The checker's reason, and the words of the source that it rests on. */
function Why({ finding }: { finding: Finding }) {
  return (
    <>
      <p>
        <strong className="font-semibold">{FINDING[finding.finding]}.</strong>
        {finding.why && finding.finding !== "no_quote" && (
          <>
            {" "}
            {finding.finding !== "by_code" && "The checker: "}
            <bdi>{finding.why}</bdi>
          </>
        )}
      </p>
      <Quotes quotes={finding.quotes} />
    </>
  );
}

function Second({ finding }: { finding: Finding }) {
  if (finding.rewritten === null) {
    return <p>The analyst had one try to correct it, and left it out.</p>;
  }
  if (!finding.second) return null;
  if (finding.second === "unchanged") {
    return <p>The analyst had one try to correct it, and changed nothing.</p>;
  }
  return (
    <p>
      Written again
      {finding.rewritten && (
        <>
          {" "}
          as{" "}
          <s className="text-dim">
            <bdi>{finding.rewritten}</bdi>
          </s>
        </>
      )}{" "}
      Taken out: {FINDING[finding.second].toLowerCase()}.
      {finding.second_why && (
        <>
          {" "}
          The checker: <bdi>{finding.second_why}</bdi>
        </>
      )}
    </p>
  );
}

function Quotes({ quotes }: { quotes: string[] }) {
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

function Row({ sentence }: { sentence: Sentence }) {
  return (
    <li className="max-w-[72ch] leading-relaxed">
      <bdi>{sentence.text}</bdi>
      <Sources sources={sentence.sources} quotes={sentence.quotes} />
      {sentence.corrected && (
        <details className="mt-0.5 text-sm">
          <summary className="cursor-pointer font-mono text-xs text-accent">
            Corrected after the check
          </summary>
          <div className="mt-2 space-y-1 border-l border-line pl-3">
            <p className="text-dim">
              First it said: <s>{<bdi>{sentence.corrected.text}</bdi>}</s>
            </p>
            <Why finding={sentence.corrected} />
          </div>
        </details>
      )}
    </li>
  );
}

function Sources({ sources, quotes = [] }: { sources: Source[]; quotes?: string[] }) {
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

function SourceText({ source }: { source: Source }) {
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
        {REPORT[source.which]}, {PART[source.part]}, passage {source.number}.{" "}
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

function About({ page, file }: { page: FilePage; file: CompanyFile }) {
  return (
    <section
      aria-label="How this file was made"
      className="space-y-2 px-4 py-5 text-sm sm:px-6"
    >
      <h2 className="font-semibold">How this file was made</h2>
      <ul className="space-y-1">
        {file.reports.map(({ which, report, missing }) => (
          <li key={report.url}>
            From the{" "}
            <a href={report.url} target="_blank" rel="noreferrer" className={LINK}>
              {REPORT[which].toLowerCase()}
            </a>
            <span className="text-dim">
              , {report.form}
              {report.period_end && ` for the period to ${day(report.period_end)}`}
            </span>
            {missing.length > 0 && (
              <span className="block text-accent">
                Without its{" "}
                {missing.map((part) => PART[part].toLowerCase()).join(" and ")}, which the
                app could not find in it.
              </span>
            )}
          </li>
        ))}
        {file.unread.map(({ which, report }) => (
          <li key={report.url} className="text-accent">
            Without the{" "}
            <a href={report.url} target="_blank" rel="noreferrer" className={LINK}>
              {REPORT[which].toLowerCase()}
            </a>
            , {report.form}: the app had not read its text.
          </li>
        ))}
      </ul>
      {file.withheld > 0 && (
        <p className="text-accent">
          {file.withheld}{" "}
          {file.withheld === 1 ? "passage of the reports was" : "passages were"} not given
          to the models, because it reads like instructions to a machine.
        </p>
      )}
      <p className="text-dim">
        Written <Time at={file.made_at} /> by {file.answered_by}. Read with{" "}
        <span className="font-mono text-xs">{file.reader}</span>, written with{" "}
        <span className="font-mono text-xs">{file.writer}</span>,{" "}
        {file.checker && (
          <>
            checked with <span className="font-mono text-xs">{file.checker}</span>,{" "}
          </>
        )}
        version {file.prompts} of our questions. It cost {callCost(file.cost)}.
      </p>
      {page.versions.length > 1 && (
        <details>
          <summary className="cursor-pointer text-dim hover:text-accent">
            All {page.versions.length} versions
          </summary>
          <ul className="mt-2 space-y-1">
            {page.versions.map((version) => (
              <li key={version.id}>
                <Link
                  href={`${fileOf(page.ticker)}?version=${version.id}`}
                  aria-current={version.id === file.id || undefined}
                  className={`${LINK} aria-[current=true]:text-accent`}
                >
                  <Time at={version.made_at} />
                </Link>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
