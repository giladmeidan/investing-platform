import Link from "next/link";
import { notFound } from "next/navigation";
import { Trouble } from "../../../../../components/reports";
import { ReportText } from "../../../../../components/report-text";
import { Retry } from "../../../../../components/retry";
import { Reading, Screen } from "../../../../../components/screen";
import { type PartName, readText } from "../../../../../lib/api";
import { PART, REPORT } from "../../../../../lib/reports";
import { statusEveryMs } from "../../../../../lib/settings";

type Props = {
  params: Promise<{ ticker: string; which: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

export async function generateMetadata({ params }: Props) {
  return { title: `${decodeURIComponent((await params).ticker)} report` };
}

export default async function Page({ params, searchParams }: Props) {
  const { which, ...rest } = await params;
  const ticker = decodeURIComponent(rest.ticker);
  if (which !== "annual" && which !== "quarterly") notFound();
  const { part } = await searchParams;
  const wanted =
    typeof part === "string" && Object.hasOwn(PART, part)
      ? (part as PartName)
      : undefined;
  const answer = await readText(ticker, which, wanted);
  const company = `/companies/${encodeURIComponent(ticker)}`;
  if (!answer.ok) {
    if (answer.problem === "not_found") notFound();
    return (
      <Screen title={REPORT[which]} fact={ticker}>
        <Reading>
          <p>
            This report cannot be read, because{" "}
            {answer.problem === "database" ? "the database" : "the app's API"} is not
            answering. It will appear here by itself when that works again.
          </p>
        </Reading>
        <Retry everyMs={statusEveryMs()} />
      </Screen>
    );
  }
  const { data } = answer;
  return (
    <Screen title={`${data.name}: ${REPORT[which].toLowerCase()}`} fact={data.ticker}>
      <p className="border-b border-line px-4 py-2.5 text-sm sm:px-6">
        <Link
          href={company}
          className="underline decoration-faint underline-offset-4 hover:decoration-accent"
        >
          Back to {data.name}
        </Link>
      </p>
      {data.text?.shown ? (
        <ReportText
          page={data}
          linkTo={(name) => `${company}/reports/${which}?part=${name}`}
        />
      ) : (
        <Reading>
          <p>No text of this report yet. Refresh on the company&apos;s page reads it.</p>
          {data.text && <Trouble text={data.text} />}
        </Reading>
      )}
    </Screen>
  );
}
