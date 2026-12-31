// The only way to the API. Runs on the web server, never in the browser.
import type { components, paths } from "./api-types";

type ErrorAnswer = components["schemas"]["ErrorAnswer"];
type Method = "get" | "post";
type Answer<Path extends keyof paths, M extends Method> =
  paths[Path] extends Record<
    M,
    { responses: { 200: { content: { "application/json": infer Body } } } }
  >
    ? Body
    : never;
type PathWith<M extends Method> = {
  [Path in keyof paths]: Answer<Path, M> extends never ? never : Path;
}[keyof paths];

/** What is not working: the database, or the API as a whole. */
export type Problem = "database" | "api";
export type Result<Body, Failure = Problem> =
  { ok: true; data: Body } | { ok: false; problem: Failure };

export function read<Path extends PathWith<"get">>(
  path: Path,
): Promise<Result<Answer<Path, "get">>> {
  return known(ask("GET", path, timeoutMs()));
}

type Company = Answer<"/companies/{ticker}", "get">;
type Refreshed = Answer<"/companies/{ticker}/refresh", "post">;

export function readCompany(
  ticker: string,
): Promise<Result<Company, Problem | "not_found">> {
  return ask("GET", `/companies/${encodeURIComponent(ticker)}`, timeoutMs());
}

export type Span = "month" | "year" | "five_years";
export type Currency = "USD" | "ILS";
type Prices = Answer<"/companies/{ticker}/prices", "get">;
type NewsPath = "/companies/{ticker}/news";

export function readPrices(
  ticker: string,
  span: Span,
  currency: Currency | undefined,
): Promise<Result<Prices>> {
  const choice = new URLSearchParams({ span, ...(currency && { currency }) });
  const path = `/companies/${encodeURIComponent(ticker)}/prices?${choice}`;
  return known(ask("GET", path, timeoutMs()));
}

export function readValuation(
  ticker: string,
): Promise<Result<Answer<"/companies/{ticker}/valuation", "get">>> {
  const path = `/companies/${encodeURIComponent(ticker)}/valuation`;
  return known(ask("GET", path, timeoutMs()));
}

export function readNews(ticker: string): Promise<Result<Answer<NewsPath, "get">>> {
  const path = `/companies/${encodeURIComponent(ticker)}/news`;
  return known(ask("GET", path, timeoutMs()));
}

export type Which = "annual" | "quarterly";
export type PartName = components["schemas"]["ShownPart"]["name"];

export function readTexts(
  ticker: string,
): Promise<Result<Answer<"/companies/{ticker}/texts", "get">>> {
  return known(ask("GET", `/companies/${encodeURIComponent(ticker)}/texts`, timeoutMs()));
}

export function readText(
  ticker: string,
  which: Which,
  part: PartName | undefined,
): Promise<
  Result<Answer<"/companies/{ticker}/texts/{which}", "get">, Problem | "not_found">
> {
  const choice = part ? `?${new URLSearchParams({ part })}` : "";
  const path = `/companies/${encodeURIComponent(ticker)}/texts/${which}${choice}`;
  return ask("GET", path, timeoutMs());
}

export function readAnnouncements(
  ticker: string,
): Promise<Result<Answer<"/companies/{ticker}/announcements", "get">>> {
  const path = `/companies/${encodeURIComponent(ticker)}/announcements`;
  return known(ask("GET", path, timeoutMs()));
}

/** Without a page: the press release, if there is one. */
export function readAnnouncement(
  ticker: string,
  number: string,
  page: number | undefined,
): Promise<
  Result<
    Answer<"/companies/{ticker}/announcements/{number}", "get">,
    Problem | "not_found"
  >
> {
  const choice = page === undefined ? "" : `?document=${page}`;
  const path = `/companies/${encodeURIComponent(ticker)}/announcements/${number}${choice}`;
  return ask("GET", path, timeoutMs());
}

type FilePath = "/companies/{ticker}/file";

/** The newest version of the company's file, or the one with this number. */
export function readFile(
  ticker: string,
  version?: number,
): Promise<Result<Answer<FilePath, "get">, Problem | "not_found">> {
  const choice = version === undefined ? "" : `?version=${version}`;
  const path = `/companies/${encodeURIComponent(ticker)}/file${choice}`;
  return ask("GET", path, timeoutMs());
}

/** Starts the writing, which costs money, and does not wait for its end. */
export function writeFile(ticker: string): Promise<Result<Answer<FilePath, "post">>> {
  const path = `/companies/${encodeURIComponent(ticker)}/file`;
  return known(ask("POST", path, timeoutMs()));
}

type IdeaPath = "/companies/{ticker}/idea";

/** Whether the floor can look for an idea on this company, and what came of the last looks. */
export function readIdeaPanel(ticker: string): Promise<Result<Answer<IdeaPath, "get">>> {
  const path = `/companies/${encodeURIComponent(ticker)}/idea`;
  return known(ask("GET", path, timeoutMs()));
}

/** Starts a look for an idea, which costs money, and does not wait for its end. */
export function lookForIdea(ticker: string): Promise<Result<Answer<IdeaPath, "post">>> {
  const path = `/companies/${encodeURIComponent(ticker)}/idea`;
  return known(ask("POST", path, timeoutMs()));
}

export function readIdea(
  number: number,
): Promise<Result<Answer<"/ideas/{number}", "get">, Problem | "not_found">> {
  return ask("GET", `/ideas/${number}`, timeoutMs());
}

/** How an idea did, and what the owner said. A look that found no idea has none. */
export function readRecord(
  number: number,
): Promise<Result<Answer<"/ideas/{number}/record", "get">, Problem | "not_found">> {
  return ask("GET", `/ideas/${number}/record`, timeoutMs());
}

type Said = components["schemas"]["Said"];
type Kept = Promise<Result<components["schemas"]["Kept"]>>;

export function sayAboutIdea(number: number, said: Said): Kept {
  return known(ask("POST", `/ideas/${number}/feedback`, timeoutMs(), said));
}

/** Whether something happened that only the owner can check. */
export function checkIdea(number: number, happened: boolean): Kept {
  return known(ask("POST", `/ideas/${number}/check`, timeoutMs(), { happened }));
}

export function endIdea(number: number, reason: string): Kept {
  return known(ask("POST", `/ideas/${number}/end`, timeoutMs(), { reason }));
}

/** Turns the daily runs on or off. */
export function setAutomatic(
  on: boolean,
): Promise<Result<Answer<"/floor/automatic", "post">>> {
  return known(ask("POST", `/floor/automatic?on=${on}`, timeoutMs()));
}

/** Has the missing files written. `highest` is the cost that stood beside the button. */
export function writeFiles(
  highest: string,
): Promise<Result<Answer<"/floor/files", "post">>> {
  const choice = new URLSearchParams({ highest });
  return known(ask("POST", `/floor/files?${choice}`, timeoutMs()));
}

/** The last questions with their answers, or the hidden ones. */
export function readQuestions(hidden: boolean): Promise<Result<Answer<"/ask", "get">>> {
  return known(ask("GET", `/ask?hidden=${hidden}`, timeoutMs()));
}

/** Starts an answer, which costs money, and does not wait for it. */
export function askTheFloor(question: string): Promise<Result<Answer<"/ask", "post">>> {
  return known(ask("POST", "/ask", timeoutMs(), { question }));
}

/** Out of sight or back. Nothing is deleted. */
export function hideQuestion(
  id: string,
  hidden: boolean,
): Promise<Result<Answer<"/ask/{number}/hidden", "post">>> {
  const path = `/ask/${encodeURIComponent(id)}/hidden?hidden=${hidden}`;
  return known(ask("POST", path, timeoutMs()));
}

/**
 * Waits for the outside sources, so it may take much longer than reading. A problem with one
 * source never stops the others. False: the API never said how one of them went.
 */
export async function refreshCompany(ticker: string, reports: boolean): Promise<boolean> {
  const wait = Number(process.env.REFRESH_TIMEOUT_MS ?? 100000);
  const path = `/companies/${encodeURIComponent(ticker)}`;
  const refresh = (one: string) => ask<Refreshed>("POST", `${one}/refresh`, wait);
  // The figures come first: with them comes the list of reports that have a text. After a
  // refusal the SEC is not asked again.
  const fromTheSec = async () => {
    const figures = await refresh(path);
    if (figures.ok && figures.data.problem === "refused") return figures;
    const texts = await refresh(`${path}/texts`);
    if (texts.ok && texts.data.problem === "refused") return texts;
    const announcements = await refresh(`${path}/announcements`);
    return [figures, texts].find((answer) => !answer.ok) ?? announcements;
  };
  const answers = await Promise.all([
    ...(reports ? [fromTheSec()] : []),
    ...[`${path}/prices`, "/dollar", `${path}/news`].map(refresh),
  ]);
  return answers.every((answer) => answer.ok);
}

const timeoutMs = () => Number(process.env.API_TIMEOUT_MS ?? 8000);

async function known<Body>(
  asked: Promise<Result<Body, Problem | "not_found">>,
): Promise<Result<Body>> {
  const answer = await asked;
  if (answer.ok) return answer;
  return { ok: false, problem: answer.problem === "not_found" ? "api" : answer.problem };
}

async function ask<Body>(
  method: string,
  path: string,
  waitMs: number,
  sent?: unknown,
): Promise<Result<Body, Problem | "not_found">> {
  try {
    const response = await fetch(
      `${process.env.API_URL ?? "http://127.0.0.1:8100"}${path}`,
      {
        method,
        cache: "no-store",
        signal: AbortSignal.timeout(waitMs),
        ...(sent !== undefined && {
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(sent),
        }),
      },
    );
    const body: unknown = await response.json();
    if (response.ok) return { ok: true, data: body as Body };
    const code = (body as Partial<ErrorAnswer>).error?.code;
    if (code === "database_unavailable") return { ok: false, problem: "database" };
    return { ok: false, problem: code === "not_found" ? "not_found" : "api" };
  } catch (error) {
    console.error(`the API did not answer ${path}:`, error);
    return { ok: false, problem: "api" };
  }
}
