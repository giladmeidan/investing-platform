import { read } from "../../lib/api";
import type { Problem } from "../../lib/api";

export type Status = { problem: Problem | null };

/** The browser asks this every few seconds, see components/status.tsx. */
export async function GET() {
  const health = await read("/health");
  return Response.json({ problem: health.ok ? null : health.problem } satisfies Status);
}
