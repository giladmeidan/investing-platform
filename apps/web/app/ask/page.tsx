import { Reading, Screen } from "../../components/screen";

export const metadata = { title: "Ask" };

export default function Page() {
  return (
    <Screen title="Ask">
      <Reading>
        <p>You will ask the floor a question here and get an answer with its sources.</p>
      </Reading>
    </Screen>
  );
}
