import { Reading, Screen } from "../../components/screen";

export const metadata = { title: "Today" };

export default function Page() {
  return (
    <Screen title="Today">
      <Reading>
        <p>The morning note on trading days, and the Saturday meeting, will be here.</p>
      </Reading>
    </Screen>
  );
}
