import { Reading, Screen } from "../../components/screen";

export default function Loading() {
  return (
    <Screen title="Companies">
      <Reading>
        <p role="status">Reading from the database.</p>
      </Reading>
    </Screen>
  );
}
