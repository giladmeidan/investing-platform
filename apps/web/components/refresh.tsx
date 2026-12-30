"use client";

import { useFormStatus } from "react-dom";

export function RefreshButton() {
  const { pending } = useFormStatus();
  return (
    <button
      type="submit"
      disabled={pending}
      className="rounded-sm border border-line bg-raised px-3 py-1 text-sm hover:border-dim disabled:text-dim"
    >
      {pending ? "Reading the reports" : "Refresh"}
    </button>
  );
}
