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

/** A switch that is sent with its form. It shows what is, and changes once the server did it. */
export function Switch({ on, label }: { on: boolean; label: string }) {
  const { pending } = useFormStatus();
  return (
    <button
      type="submit"
      role="switch"
      aria-checked={on}
      aria-label={label}
      disabled={pending}
      className="inline-flex items-center gap-2 rounded-sm border border-line bg-raised px-3 py-1 text-sm hover:border-dim disabled:text-dim"
    >
      <span
        aria-hidden
        className={`size-2 rounded-full ${on ? "bg-good" : "bg-faint"}`}
      />
      {on ? "On" : "Off"}
    </button>
  );
}
