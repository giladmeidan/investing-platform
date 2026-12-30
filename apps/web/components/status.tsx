"use client";

import { createContext, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import type { Status } from "../app/status/route";

type State = "checking" | "ok" | "database" | "api" | "web";

const Current = createContext<State>("checking");

const TEXT: Record<Exclude<State, "checking" | "ok">, string> = {
  database: "The database is not answering.",
  api: "The app's API is not answering.",
  web: "The app has stopped.",
};

export function StatusProvider(props: { everyMs: number; children: ReactNode }) {
  const { everyMs, children } = props;
  const [state, setState] = useState<State>("checking");

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    let gone = false;
    async function check() {
      let next: State;
      try {
        const answer = (await (await fetch("/status")).json()) as Status;
        next = answer.problem ?? "ok";
      } catch {
        next = "web";
      }
      if (gone) return;
      setState(next);
      timer = setTimeout(check, everyMs);
    }
    void check();
    return () => {
      gone = true;
      clearTimeout(timer);
    };
  }, [everyMs]);

  return <Current value={state}>{children}</Current>;
}

/** Above every screen while something is not working. */
export function StatusBanner() {
  const state = useContext(Current);
  return (
    <div role="alert">
      {state !== "checking" && state !== "ok" && (
        <p className="border-b border-bad/40 bg-bad/10 px-4 py-2 text-sm text-ink sm:px-6">
          <strong className="font-semibold text-bad">{TEXT[state]}</strong> If this does
          not go away in a minute, run <code className="font-mono">make start</code>.
        </p>
      )}
    </div>
  );
}

/** The line at the foot of the menu. */
export function StatusLine() {
  const state = useContext(Current);
  const [dot, text] =
    state === "ok"
      ? ["bg-good", "Database connected"]
      : state === "checking"
        ? ["bg-faint", "Checking the database"]
        : ["bg-bad", TEXT[state]];
  return (
    <p className="flex items-center gap-2 text-xs text-dim">
      <span aria-hidden className={`size-1.5 shrink-0 rounded-full ${dot}`} />
      {text}
    </p>
  );
}
