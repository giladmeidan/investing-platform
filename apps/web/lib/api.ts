// The only way to the API. Runs on the web server, never in the browser.
import type { components, paths } from "./api-types";

type ErrorAnswer = components["schemas"]["ErrorAnswer"];
type Answer<Path extends keyof paths> = paths[Path] extends {
  get: { responses: { 200: { content: { "application/json": infer Body } } } };
}
  ? Body
  : never;

/** What is not working: the database, or the API as a whole. */
export type Problem = "database" | "api";
export type Result<Body> = { ok: true; data: Body } | { ok: false; problem: Problem };

export async function read<Path extends keyof paths>(
  path: Path,
): Promise<Result<Answer<Path>>> {
  try {
    const response = await fetch(
      `${process.env.API_URL ?? "http://127.0.0.1:8100"}${path}`,
      {
        cache: "no-store",
        signal: AbortSignal.timeout(Number(process.env.API_TIMEOUT_MS ?? 8000)),
      },
    );
    const body: unknown = await response.json();
    if (response.ok) return { ok: true, data: body as Answer<Path> };
    const code = (body as Partial<ErrorAnswer>).error?.code;
    return { ok: false, problem: code === "database_unavailable" ? "database" : "api" };
  } catch (error) {
    console.error(`the API did not answer ${path}:`, error);
    return { ok: false, problem: "api" };
  }
}
