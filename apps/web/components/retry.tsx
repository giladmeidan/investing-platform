"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

/** Loads the screen again and again while it is on the page, so that it recovers by itself. */
export function Retry({ everyMs }: { everyMs: number }) {
  const router = useRouter();
  useEffect(() => {
    const timer = setInterval(() => router.refresh(), everyMs);
    return () => clearInterval(timer);
  }, [router, everyMs]);
  return null;
}
