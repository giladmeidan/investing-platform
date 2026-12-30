import "@fontsource-variable/ibm-plex-sans";
import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource/ibm-plex-mono/500.css";
import "./globals.css";
import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Menu } from "../components/menu";
import { StatusBanner, StatusLine, StatusProvider } from "../components/status";
import { statusEveryMs } from "../lib/settings";

export const metadata: Metadata = {
  title: { default: "The Research Floor", template: "%s · The Research Floor" },
};

// Settings are read when the app runs, not when it is built.
export const dynamic = "force-dynamic";

export default function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="flex h-dvh flex-col-reverse sm:flex-row">
        <StatusProvider everyMs={statusEveryMs()}>
          <div className="shrink-0 border-t border-line bg-panel sm:flex sm:w-52 sm:flex-col sm:border-t-0 sm:border-r">
            <p className="hidden h-12 items-center border-b border-line px-4 text-sm font-semibold sm:flex">
              The Research Floor
            </p>
            <div className="sm:flex-1 sm:py-2">
              <Menu />
            </div>
            <div className="hidden border-t border-line px-4 py-3 sm:block">
              <StatusLine />
            </div>
          </div>
          <main className="min-h-0 min-w-0 flex-1 overflow-y-auto">
            <StatusBanner />
            {children}
          </main>
        </StatusProvider>
      </body>
    </html>
  );
}
