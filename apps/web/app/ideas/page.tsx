import Link from "next/link";
import { LINK } from "../../components/ideas";
import { Ideas } from "../../components/record";
import { Retry } from "../../components/retry";
import { Reading, Screen } from "../../components/screen";
import { read } from "../../lib/api";
import { statusEveryMs } from "../../lib/settings";

export const metadata = { title: "Ideas" };

/** The start of a sentence. */
function Search() {
  return (
    <Link href="/activity#search" className={LINK}>
      What the floor looked at by itself, and what it chose
    </Link>
  );
}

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
            <Link href="/companies" className={LINK}>
              a company
            </Link>{" "}
            and press &quot;Look for an idea&quot;. What comes of it is kept here, with
            the case for and the case against, also when the challenger rejects it.
          </p>
          <p>
            Once a week the floor also looks by itself, when automatic runs are on.{" "}
            <Search /> is on Floor activity.
          </p>
        </Reading>
      ) : (
        <>
          <Ideas page={ideas.data} />
          <p className="px-4 py-5 text-sm text-dim sm:px-6">
            <Search /> is on Floor activity.
          </p>
        </>
      )}
    </Screen>
  );
}
