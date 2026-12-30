import { Reading, Screen } from "../../components/screen";

export default function Loading() {
  return (
    <Screen title="Companies">
      <Reading>
        <p role="status">Reading the company list.</p>
      </Reading>
    </Screen>
  );
}
