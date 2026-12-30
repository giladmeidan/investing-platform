import { Reading, Screen } from "../components/screen";

export default function NotFound() {
  return (
    <Screen title="No such screen">
      <Reading>
        <p>There is nothing at this address. Choose a screen from the menu.</p>
      </Reading>
    </Screen>
  );
}
