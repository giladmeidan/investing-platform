import Link from "next/link";
import { Ideas } from "../../components/record";
import { Retry } from "../../components/retry";
import { Reading, Screen } from "../../components/screen";
import { read } from "../../lib/api";
import { statusEveryMs } from "../../lib/settings";

export const metadata = { title: "Ideas" };

export default async function Page() {
  const ideas = await read("/record");
  if (!ideas.ok) {
    return (
      <Screen title="Ideas">
        <Reading>
          <p>
            {ideas.problem === "database"
              ? "The ideas cannot be read, because the database is not answering."
              : "The ideas cannot be read, because the app's API is not answering."}{" "}
            They will appear here by themselves when that works again.
          </p>
        </Reading>
        <Retry everyMs={statusEveryMs()} />
      </Screen>
    );
  }
  const length = ideas.data.rows.length + ideas.data.none.length;
  return (
    <Screen
      title="Ideas"
      fact={length > 0 ? `${ideas.data.rows.length} logged` : undefined}
    >
      {length === 0 ? (
        <Reading>
          <p>
            No ideas yet. Open{" "}
            <Link
              href="/companies"
              className="underline decoration-faint underline-offset-4 hover:decoration-accent"
            >
              a company
            </Link>{" "}
            and press &quot;Look for an idea&quot;. What comes of it is kept here, with
            the case for and the case against, also when the challenger rejects it.
          </p>
        </Reading>
      ) : (
        <Ideas page={ideas.data} />
      )}
    </Screen>
  );
}
