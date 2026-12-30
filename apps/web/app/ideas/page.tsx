import { Reading, Screen } from "../../components/screen";

export const metadata = { title: "Ideas" };

export default function Page() {
  return (
    <Screen title="Ideas">
      <Reading>
        <p>
          Idea cards will be here, each with the case for, the case against and what would
          prove it wrong.
        </p>
      </Reading>
    </Screen>
  );
}
