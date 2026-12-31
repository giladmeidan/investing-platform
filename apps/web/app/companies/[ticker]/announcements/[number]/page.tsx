import Link from "next/link";
import { notFound } from "next/navigation";
import { AnnouncementText } from "../../../../../components/announcements";
import { Retry } from "../../../../../components/retry";
import { Reading, Screen } from "../../../../../components/screen";
import { readAnnouncement } from "../../../../../lib/api";
import { statusEveryMs } from "../../../../../lib/settings";

type Props = {
  params: Promise<{ ticker: string; number: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

export async function generateMetadata({ params }: Props) {
  return { title: `${decodeURIComponent((await params).ticker)} announcement` };
}

export default async function Page({ params, searchParams }: Props) {
  const given = await params;
  const ticker = decodeURIComponent(given.ticker);
  if (!/^\d{10}-\d{2}-\d{6}$/.test(given.number)) notFound();
  const { page } = await searchParams;
  const wanted =
    typeof page === "string" && /^\d{1,4}$/.test(page) ? Number(page) : undefined;
  const answer = await readAnnouncement(ticker, given.number, wanted);
  const company = `/companies/${encodeURIComponent(ticker)}`;
  if (!answer.ok) {
    if (answer.problem === "not_found") notFound();
    return (
      <Screen title="Announcement" fact={ticker}>
        <Reading>
          <p>
            This announcement cannot be read, because{" "}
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
    <Screen title={`${data.name}: announcement`} fact={data.ticker}>
      <p className="border-b border-line px-4 py-2.5 text-sm sm:px-6">
        <Link
          href={company}
          className="underline decoration-faint underline-offset-4 hover:decoration-accent"
        >
          Back to {data.name}
        </Link>
      </p>
      <AnnouncementText
        page={data}
        linkTo={(position) => `${company}/announcements/${given.number}?page=${position}`}
      />
    </Screen>
  );
}
