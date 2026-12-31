import { Ask } from "../../components/ask";
import { Retry } from "../../components/retry";
import { Reading, Screen } from "../../components/screen";
import { readQuestions } from "../../lib/api";
import { statusEveryMs } from "../../lib/settings";

export const metadata = { title: "Ask" };

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

export default async function Page({ searchParams }: Props) {
  const { hidden, pressed } = await searchParams;
  const answer = await readQuestions(hidden === "1");
  if (!answer.ok) {
    return (
      <Screen title="Ask">
        <Reading>
          <p>
            Nothing can be asked now, because{" "}
            {answer.problem === "database" ? "the database" : "the app's API"} is not
            answering. This page comes back by itself when that works again.
          </p>
        </Reading>
        <Retry everyMs={statusEveryMs()} />
      </Screen>
    );
  }
  return (
    <Screen title="Ask">
      <Ask
        page={answer.data}
        hidden={hidden === "1"}
        pressed={pressed === "failed" || pressed === "refused" ? pressed : undefined}
      />
    </Screen>
  );
}
