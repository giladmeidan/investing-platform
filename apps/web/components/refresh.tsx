"use client";

import { useFormStatus } from "react-dom";

export function RefreshButton() {
  return <SubmitButton pendingText="Reading">Refresh</SubmitButton>;
}

/** Cannot be pressed twice while the server works on the first press. */
export function SubmitButton(props: { pendingText: string; children: string }) {
  const { pending } = useFormStatus();
  return (
    <button
      type="submit"
      disabled={pending}
      className="rounded-sm border border-line bg-raised px-3 py-1 text-sm hover:border-dim disabled:text-dim"
    >
      {pending ? props.pendingText : props.children}
    </button>
  );
}
