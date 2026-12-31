import Link from "next/link";
import { notFound } from "next/navigation";
import { FileText, Writing } from "../../../../components/company-file";
import { Retry } from "../../../../components/retry";
import { Reading, Screen } from "../../../../components/screen";
import { readFile } from "../../../../lib/api";
import { statusEveryMs } from "../../../../lib/settings";

type Props = {
  params: Promise<{ ticker: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

const tickerOf = async ({ params }: Props) => decodeURIComponent((await params).ticker);

export async function generateMetadata(props: Props) {
  return { title: `${await tickerOf(props)} file` };
}

export default async function Page(props: Props) {
  const ticker = await tickerOf(props);
  const { version, write } = await props.searchParams;
  if (version !== undefined && !/^[1-9]\d{0,8}$/.test(String(version))) notFound();
  const answer = await readFile(ticker, version ? Number(version) : undefined);
  if (!answer.ok) {
    if (answer.problem === "not_found") notFound();
    return (
      <Screen title="Company file" fact={ticker}>
        <Reading>
          <p>
            This file cannot be read, because{" "}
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
    <Screen title={`${data.name}: company file`} fact={data.ticker}>
      <p className="border-b border-line px-4 py-2.5 text-sm sm:px-6">
        <Link
          href={`/companies/${encodeURIComponent(ticker)}`}
          className="underline decoration-faint underline-offset-4 hover:decoration-accent"
        >
          Back to {data.name}
        </Link>
      </p>
      <div className="border-b border-line px-4 py-4 text-sm sm:px-6">
        <Writing page={data} failed={write === "failed"} />
      </div>
      {data.file && <FileText page={data} file={data.file} />}
    </Screen>
  );
}
