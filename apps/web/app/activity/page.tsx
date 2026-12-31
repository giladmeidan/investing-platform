import { Activity } from "../../components/activity";
import { Floor } from "../../components/floor";
import { Retry } from "../../components/retry";
import { Scout } from "../../components/scout";
import { Reading, Screen } from "../../components/screen";
import { read } from "../../lib/api";
import { statusEveryMs } from "../../lib/settings";

export const metadata = { title: "Floor activity" };

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

export default async function Page({ searchParams }: Props) {
  const { pressed } = await searchParams;
  const [floor, scout, activity] = await Promise.all([
    read("/floor"),
    read("/scout"),
    read("/activity"),
  ]);
  if (!floor.ok || !scout.ok || !activity.ok) {
    const failed = [floor, scout, activity].find((one) => !one.ok) ?? floor;
    return (
      <Screen title="Floor activity">
        <Reading>
          <p>
            {!failed.ok && failed.problem === "database"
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
      <Floor
        floor={floor.data}
        pressed={pressed === "failed" || pressed === "changed" ? pressed : undefined}
      />
      <Scout scout={scout.data} automatic={floor.data.automatic} />
      <Activity activity={activity.data} files={floor.data.files} />
    </Screen>
  );
}
