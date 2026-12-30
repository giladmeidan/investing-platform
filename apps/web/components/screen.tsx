import type { ReactNode } from "react";

/** The frame of every screen: its name, a short fact beside it, and the content. */
export function Screen(props: { title: string; fact?: string; children: ReactNode }) {
  return (
    <>
      <header className="flex h-12 items-center gap-3 border-b border-line px-4 sm:px-6">
        <h1 className="text-base font-semibold">{props.title}</h1>
        {props.fact && <p className="font-mono text-xs text-dim">{props.fact}</p>}
      </header>
      {props.children}
    </>
  );
}

/** A page to read: larger text and short lines. */
export function Reading({ children }: { children: ReactNode }) {
  return (
    <div className="max-w-[68ch] px-4 py-6 text-[1.0625rem] leading-relaxed text-ink/90 sm:px-6 sm:py-8">
      {children}
    </div>
  );
}
