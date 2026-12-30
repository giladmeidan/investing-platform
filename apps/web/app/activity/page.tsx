import { Reading, Screen } from "../../components/screen";

export const metadata = { title: "Floor activity" };

export default function Page() {
  return (
    <Screen title="Floor activity">
      <Reading>
        <p>What each agent did, when, and what it cost will be listed here.</p>
      </Reading>
    </Screen>
  );
}
