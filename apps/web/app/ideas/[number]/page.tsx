import Link from "next/link";
import { notFound } from "next/navigation";
import { Card } from "../../../components/ideas";
import { failureOf, Record } from "../../../components/record";
import { Retry } from "../../../components/retry";
import { Reading, Screen } from "../../../components/screen";
import { readIdea, readRecord } from "../../../lib/api";
import { statusEveryMs } from "../../../lib/settings";

type Props = {
  params: Promise<{ number: string }>;
  searchParams: Promise<{ failed?: string | string[] }>;
};

const LINK = "underline decoration-faint underline-offset-4 hover:decoration-accent";

export const metadata = { title: "Idea" };

export default async function Page({ params, searchParams }: Props) {
  const [{ number }, { failed }] = await Promise.all([params, searchParams]);
  if (!/^[1-9]\d{0,8}$/.test(number)) notFound();
  const [card, record] = await Promise.all([
    readIdea(Number(number)),
    readRecord(Number(number)),
  ]);
  if (!card.ok) {
    if (card.problem === "not_found") notFound();
    return (
      <Screen title="Idea">
        <Reading>
          <p>
            This idea cannot be read, because{" "}
            {card.problem === "database" ? "the database" : "the app's API"} is not
            answering. It will appear here by itself when that works again.
          </p>
        </Reading>
        <Retry everyMs={statusEveryMs()} />
      </Screen>
    );
  }
  const { idea } = card.data;
  return (
    <Screen title={`${idea.name}: idea`} fact={idea.ticker}>
      <p className="border-b border-line px-4 py-2.5 text-sm sm:px-6">
        <Link href="/ideas" className={LINK}>
          All ideas
        </Link>
        <span className="text-dim"> or </span>
        <Link href={`/companies/${encodeURIComponent(idea.ticker)}`} className={LINK}>
          {idea.name}
        </Link>
      </p>
      <Card card={card.data} record={record.ok ? record.data : undefined}>
        {record.ok ? (
          <Record
            record={record.data}
            watch={card.data.watch}
            failed={failureOf(failed)}
          />
        ) : (
          record.problem !== "not_found" && (
            <p role="status" className="border-b border-line px-4 py-4 text-sm sm:px-6">
              How it did since cannot be read now. Load the page again in a moment.
            </p>
          )
        )}
      </Card>
    </Screen>
  );
}
