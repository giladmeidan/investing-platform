import { Retry } from "../../components/retry";
import { Reading, Screen } from "../../components/screen";
import { Today } from "../../components/today";
import { readToday } from "../../lib/api";
import { statusEveryMs } from "../../lib/settings";

export const metadata = { title: "Today" };

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

export default async function Page({ searchParams }: Props) {
  const { day } = await searchParams;
  const wanted = typeof day === "string" && isDay(day) ? day : undefined;
  const answer = await readToday(wanted);
  if (!answer.ok) {
    return (
      <Screen title="Today">
        <Reading>
          <p>
            The daily note cannot be read, because{" "}
            {answer.problem === "database" ? "the database" : "the app's API"} is not
            answering. It will appear here by itself when that works again.
          </p>
        </Reading>
        <Retry everyMs={statusEveryMs()} />
      </Screen>
    );
  }
  return (
    <Screen title="Today">
      <Today page={answer.data} />
    </Screen>
  );
}

/** A day of the calendar. Anything else in the address shows the newest note. */
const isDay = (text: string) =>
  /^\d{4}-\d{2}-\d{2}$/.test(text) &&
  new Date(`${text}T00:00:00Z`).toJSON()?.startsWith(text) === true;
