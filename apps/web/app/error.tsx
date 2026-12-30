"use client";

import { Reading, Screen } from "../components/screen";

export default function ErrorScreen({ reset }: { reset: () => void }) {
  return (
    <Screen title="This screen failed">
      <Reading>
        <p>
          Something went wrong while making this screen. The other screens still work.
        </p>
        <button
          type="button"
          onClick={reset}
          className="mt-4 cursor-pointer rounded-sm border border-line bg-raised px-3 py-1.5 text-sm hover:border-dim"
        >
          Try again
        </button>
      </Reading>
    </Screen>
  );
}
