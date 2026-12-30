import { Activity } from "../../components/activity";
import { Retry } from "../../components/retry";
import { Reading, Screen } from "../../components/screen";
import { read } from "../../lib/api";
import { statusEveryMs } from "../../lib/settings";

export const metadata = { title: "Floor activity" };

export default async function Page() {
  const activity = await read("/activity");
  if (!activity.ok) {
    return (
      <Screen title="Floor activity">
        <Reading>
          <p>
            {activity.problem === "database"
              ? "The activity cannot be read, because the database is not answering."
              : "The activity cannot be read, because the app's API is not answering."}{" "}
            It will appear here by itself when that works again.
          </p>
        </Reading>
        <Retry everyMs={statusEveryMs()} />
      </Screen>
    );
  }
  return (
    <Screen title="Floor activity">
      <Activity activity={activity.data} />
    </Screen>
  );
}
