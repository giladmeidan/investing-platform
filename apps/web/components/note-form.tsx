"use client";

import {
  createContext,
  type ReactNode,
  useContext,
  useState,
  useTransition,
} from "react";

const Pending = createContext(false);

/** A form that keeps what was typed when it could not be stored, and says why. The action gives
 * the reason, or null once it is stored. */
export function NoteForm(props: {
  action: (form: FormData) => Promise<string | null>;
  className?: string;
  children: ReactNode;
}) {
  const [why, setWhy] = useState<string | null>(null);
  const [pending, start] = useTransition();
  return (
    <form
      // Before the page is awake the browser itself sends it, and never as part of an address.
      action={props.action as unknown as (form: FormData) => Promise<void>}
      onSubmit={(event) => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        start(async () => {
          try {
            setWhy(await props.action(form));
          } catch {
            setWhy("The app did not answer. Try again in a moment.");
          }
        });
      }}
      className={props.className}
    >
      <Pending value={pending}>{props.children}</Pending>
      {why && (
        <p role="alert">
          <strong className="font-semibold text-bad">It was not stored.</strong> {why}
        </p>
      )}
    </form>
  );
}

/** Cannot be pressed twice while the server works on the first press. */
export function NoteButton(props: { pendingText: string; children: string }) {
  const pending = useContext(Pending);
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
