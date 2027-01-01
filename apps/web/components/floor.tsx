import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { setAutomatic, writeFiles } from "../lib/api";
import {
  broughtBy,
  byCompany,
  type FloorPage,
  KIND,
  madeUp,
  type Run,
  STATE,
  took,
  WHAT,
} from "../lib/floor";
import { statusEveryMs } from "../lib/settings";
import { callCost, dollars } from "../lib/spending";
import { CELL, TITLE } from "./activity";
import { SubmitButton, Switch } from "./refresh";
import { Retry } from "./retry";
import { Time } from "./time";

/** What did not work after a press, in the address of the page. */
export type Pressed = "failed" | "changed" | undefined;

/** The daily run and its switch, the files that the owner can ask for, and the last runs. */
export function Floor({ floor, pressed }: { floor: FloorPage; pressed: Pressed }) {
  const { runs, due_now: dueNow } = floor;
  const busy = runs.some((run) =>
    ["waiting", "running", "interrupted"].includes(run.state),
  );
  return (
    <>
      {pressed && (
        <p role="status" className="border-b border-line px-4 py-2 text-sm sm:px-6">
          <strong className="font-semibold text-bad">Nothing was changed.</strong>{" "}
          {pressed === "failed"
            ? "The app's API did not answer. Try again in a moment."
            : "What you pressed was not up to date. This page is, so look again."}
        </p>
      )}
      <Automatic floor={floor} />
      <Files floor={floor} />
      <Runs runs={runs} />
      {(busy || dueNow) && <Retry everyMs={statusEveryMs()} />}
    </>
  );
}

function Automatic({ floor }: { floor: FloorPage }) {
  const { automatic, next_at: next, due_now: dueNow } = floor;
  async function change() {
    "use server";
    const answer = await setAutomatic(!automatic);
    revalidatePath("/activity");
    redirect(answer.ok ? "/activity" : "/activity?pressed=failed");
  }
  const hour = `${String(floor.hour_utc).padStart(2, "0")}:00 UTC`;
  return (
    <section aria-label="Automatic runs" className="px-4 pt-5 pb-1 text-sm sm:px-6">
      <form action={change} className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <h2 className="font-semibold">Automatic runs</h2>
        <Switch on={automatic} label="Automatic runs" />
        <p>
          {!automatic ? (
            "Nothing runs by itself."
          ) : dueNow ? (
            "Next run: now, within a minute."
          ) : next ? (
            <>
              Next run: <Time at={next} />
            </>
          ) : null}
        </p>
      </form>
      <p className="max-w-[80ch] pt-2 text-xs text-dim">
        Each day at {hour} the reports, announcements, prices and news of every company
        are read, which is free. After a day with trading the daily note is made, and AI
        writes its text for some cents when a company told something new. A company file
        is written again only when a new report is there. What was missed while this
        computer slept is made up once.
      </p>
    </section>
  );
}

function Files({ floor }: { floor: FloorPage }) {
  const { offer, waits } = floor;
  const { tickers, highest } = offer;
  async function write() {
    "use server";
    const answer = await writeFiles(highest);
    revalidatePath("/", "layout");
    const pressed = !answer.ok ? "failed" : answer.data.why_not ? "changed" : "";
    redirect(pressed ? `/activity?pressed=${pressed}` : "/activity");
  }
  if (tickers.length === 0) return null;
  const one = tickers.length === 1;
  return (
    <section
      aria-label="Files to write"
      className="space-y-2 px-4 pt-5 pb-1 text-sm sm:px-6"
    >
      <h2 className="font-semibold">Files to write</h2>
      <p className="max-w-[80ch]">
        {one ? "1 company has" : `${tickers.length} companies have`} no file, or a newer
        report than the one in it: {tickers.join(", ")}.
      </p>
      {waits && (
        <p role="status" className="max-w-[80ch]">
          <strong className="font-semibold text-accent">
            Writing waits
            {waits.until && (
              <>
                {" until "}
                <Time at={waits.until} />
              </>
            )}
            .
          </strong>{" "}
          {waits.why} That was for {waits.tickers.join(", ")}. Reading goes on.
          {!floor.automatic &&
            " Automatic runs are off, so nothing writes them by itself then."}
        </p>
      )}
      {offer.why_not ? (
        <p className="text-dim">{offer.why_not}</p>
      ) : (
        <form action={write} className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <SubmitButton pendingText="Starting">Write the files</SubmitButton>
          <p className="max-w-[80ch] text-dim">
            <strong className="font-semibold text-ink">
              It costs {dollars(highest)} at most
            </strong>
            {!one && `, ${dollars(offer.one_file)} for each`}. One that fails is tried
            again on the next days, {offer.tries} times in all, for{" "}
            {dollars(offer.one_file)} at most each time. Never more than what is left of
            this month&apos;s limit, {dollars(offer.left)}.
          </p>
        </form>
      )}
    </section>
  );
}

function Runs({ runs }: { runs: Run[] }) {
  return (
    <section aria-label="Runs" className="border-b border-line">
      <h2 className={TITLE}>Runs</h2>
      {runs.length === 0 ? (
        <p className="px-4 pb-5 text-sm text-dim sm:px-6">Nothing ran yet.</p>
      ) : (
        runs.map((run, at) => <OneRun key={run.id} run={run} open={at === 0} />)
      )}
    </section>
  );
}

function OneRun({ run, open }: { run: Run; open: boolean }) {
  const { started_at: started, due_at: due } = run;
  const time = took([run]);
  const ended = run.steps.filter((step) => step.state !== "open").length;
  return (
    <details open={open} className="border-t border-line text-sm">
      <summary className="cursor-pointer px-4 py-2 hover:bg-raised sm:px-6">
        {KIND[run.kind]}
        {started && (
          <>
            , <Time at={started} />
          </>
        )}
        <span className="ml-3 text-xs text-dim">
          {STATE[run.state]}
          {run.ended_at === null && started && `, step ${ended} of ${run.steps.length}`}
          {time && `, ${time}`}, <span className="font-mono">{callCost(run.cost)}</span>
        </span>
        <span className="block pl-4 text-xs">{broughtBy(run)}</span>
      </summary>
      {due && started && (
        <p className="px-4 pb-2 pl-8 text-xs text-dim sm:px-6 sm:pl-10">
          It was due <Time at={due} />. {madeUp(run.missed)}
        </p>
      )}
      <table className="w-full border-t border-line text-sm">
        <thead className="border-b border-line bg-panel text-xs text-dim">
          <tr>
            {["Company", "What was done", "Time", "Cost"].map((name) => (
              <th key={name} scope="col" className={CELL}>
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {byCompany(run.steps).map(({ ticker, steps }) => (
            <tr key={ticker ?? "dollar"} className="border-b border-line">
              <th scope="row" className={`${CELL} font-mono text-xs`}>
                {ticker ?? "All"}
              </th>
              <td className={CELL}>
                <ul className="flex flex-wrap gap-x-5">
                  {steps.map((step) => (
                    <li key={step.what}>
                      {WHAT[step.what]}:{" "}
                      <span
                        className={
                          step.state === "failed"
                            ? "text-bad"
                            : step.state === "put_off"
                              ? "text-accent"
                              : "text-dim"
                        }
                      >
                        {step.state === "open"
                          ? step.started_at && run.state === "running"
                            ? "under way"
                            : "not yet"
                          : step.said}
                      </span>
                    </li>
                  ))}
                </ul>
              </td>
              <td className={`${CELL} text-xs whitespace-nowrap text-dim`}>
                {took(steps)}
              </td>
              <td className={`${CELL} font-mono text-xs`}>
                {callCost(String(steps.reduce((sum, one) => sum + Number(one.cost), 0)))}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}
