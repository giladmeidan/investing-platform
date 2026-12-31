import Link from "next/link";
import type { components } from "../lib/api-types";
import { callCost, dollars, monthOf, spentOf } from "../lib/spending";
import { Time } from "./time";

type Data = components["schemas"]["Activity"];
type Budget = Data["budgets"][number];
type RunCalls = Data["runs"][number];
type Call = RunCalls["calls"][number];
type FileOf = components["schemas"]["CallsOf"];

const PURPOSE: Record<Budget["purpose"], string> = { run: "Running", test: "Testing" };

const WORK: Record<FileOf["kind"], string> = {
  file: "Company file of",
  idea: "Look for an idea on",
};

const STATE: Record<Call["state"], string> = {
  open: "Waiting for the answer",
  answered: "Answered",
  failed: "Failed",
  unknown: "Not known",
  stopped: "Not made",
};

export const CELL =
  "py-1.5 pr-3 text-left align-top font-normal first:pl-4 last:pr-4 sm:pr-6 sm:first:pl-6 sm:last:pr-6";
const HEAD = "border-b border-line bg-panel text-xs text-dim";
export const TITLE = "px-4 pt-5 pb-2 text-sm font-semibold sm:px-6";
const WIDE_ONLY = "hidden sm:table-cell";

/** Is AI on, what it cost this month, and each call. Nothing here can make a call. */
export function Activity({ activity, files }: { activity: Data; files: FileOf[] }) {
  return (
    <>
      {activity.off && <Off why={activity.off} />}
      <Spending activity={activity} />
      <Calls activity={activity} files={files} />
    </>
  );
}

function Off({ why }: { why: string }) {
  return (
    <div
      role="status"
      className="border-b border-line bg-raised px-4 py-3 text-sm sm:px-6"
    >
      <p>
        <strong className="font-semibold text-accent">{why}</strong> Everything else works
        as before. To turn it on, add this line to the file{" "}
        <code className="font-mono">.env</code> with the key from the Claude Console, then
        run <code className="font-mono">make start</code>:
      </p>
      <p className="pt-2 font-mono text-xs wrap-anywhere">
        FLOOR_ANTHROPIC_API_KEY=&lt;your key&gt;
      </p>
    </div>
  );
}

function Spending({ activity }: { activity: Data }) {
  const month = monthOf(activity.month);
  return (
    <section aria-label="AI spending">
      <h2 className={TITLE}>
        AI spending <span className="ml-3 font-normal text-dim">{month.name}, UTC</span>
      </h2>
      <table className="w-full max-w-[80ch] text-sm">
        <tbody>
          {activity.budgets.map((budget) => (
            <tr key={budget.purpose} className="border-y border-line">
              <th scope="row" className={CELL}>
                {PURPOSE[budget.purpose]}
              </th>
              <td className={CELL}>
                <span className="font-mono">{spentOf(budget.spent, budget.limit)}</span>{" "}
                of <span className="font-mono">{dollars(budget.limit)}</span>
                <Full budget={budget} next={month.next} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="max-w-[80ch] px-4 pt-2 pb-1 text-xs text-dim sm:px-6">
        Before each call the most it could cost is set aside. A call that could pass a
        limit is not made. One run may cost {dollars(activity.one_run_limit)} at most.
      </p>
    </section>
  );
}

function Full({ budget, next }: { budget: Budget; next: string }) {
  if (Number(budget.spent) < Number(budget.limit)) return null;
  return (
    <span className="block text-xs text-bad">
      {Number(budget.limit) === 0
        ? "The limit is 0, so no call is made."
        : `Used up. No call is made before ${next}.`}
    </span>
  );
}

function Calls({ activity, files }: { activity: Data; files: FileOf[] }) {
  const { runs, runs_in_all: all } = activity;
  const about = new Map(files.map((file) => [file.run_id, file]));
  return (
    <section aria-label="AI calls">
      <h2 className={TITLE}>
        AI calls
        {all > runs.length && (
          <span className="ml-3 font-normal text-dim">
            of the last {runs.length} runs of {all}
          </span>
        )}
      </h2>
      {runs.length === 0 ? (
        <p className="px-4 pb-5 text-sm text-dim sm:px-6">No call was made yet.</p>
      ) : (
        runs.map((run) => (
          <CallsOfRun key={run.run_id} run={run} about={about.get(run.run_id)} />
        ))
      )}
    </section>
  );
}

function CallsOfRun({ run, about }: { run: RunCalls; about: FileOf | undefined }) {
  const agents = [...new Set(run.calls.map((call) => call.agent))].join(", ");
  const bad = run.calls.filter((call) => call.why).length;
  return (
    <details className="border-t border-line text-sm">
      <summary className="cursor-pointer px-4 py-2 hover:bg-raised sm:px-6">
        {about
          ? `${WORK[about.kind]} ${about.ticker}`
          : `${PURPOSE[run.purpose]}: ${agents}`}
        <span className="ml-3 text-xs text-dim">
          <Time at={run.first_at} />,{" "}
          {run.calls.length === 1 ? "1 call" : `${run.calls.length} calls`},{" "}
          <span className="font-mono">{callCost(run.cost)}</span>
          {run.highest && " at most"}
          {bad > 0 && <span className="text-bad">, {bad} without a usable answer</span>}
        </span>
      </summary>
      {about && (
        <p className="px-4 pb-2 text-xs sm:px-6">
          <Link
            href={`/companies/${encodeURIComponent(about.ticker)}${about.kind === "file" ? "/file" : "#idea"}`}
            className="underline decoration-faint underline-offset-4 hover:decoration-accent"
          >
            {about.kind === "file"
              ? `Open the file of ${about.ticker}`
              : `Open ${about.ticker}, with what came of it`}
          </Link>
        </p>
      )}
      <table className="w-full border-t border-line text-sm">
        <thead className={HEAD}>
          <tr>
            <th scope="col" className={CELL}>
              Agent
            </th>
            <th scope="col" className={`${CELL} ${WIDE_ONLY}`}>
              Model
            </th>
            <th scope="col" className={CELL}>
              Result
            </th>
            <th scope="col" className={`${CELL} ${WIDE_ONLY}`}>
              Tokens
            </th>
            <th scope="col" className={CELL}>
              Cost
            </th>
          </tr>
        </thead>
        <tbody>
          {run.calls.map((call) => (
            <Row key={call.id} call={call} />
          ))}
        </tbody>
      </table>
    </details>
  );
}

function Row({ call }: { call: Call }) {
  return (
    <tr className="border-b border-line">
      <th scope="row" className={CELL}>
        {call.agent}
        <span className="block text-xs text-dim">
          {PURPOSE[call.purpose]}, <Time at={call.asked_at} />
        </span>
      </th>
      <td className={`${CELL} ${WIDE_ONLY}`}>
        <span className="font-mono text-xs">{call.model}</span>
        <span className="block text-xs text-dim">{call.source}</span>
      </td>
      <td className={CELL}>
        <span className={call.why ? "text-bad" : undefined}>{STATE[call.state]}</span>
        {call.why && (
          <span className="block max-w-[44ch] text-xs text-dim">{call.why}</span>
        )}
      </td>
      <td className={`${CELL} ${WIDE_ONLY} text-xs text-dim`}>
        {call.input_tokens === null || call.output_tokens === null ? (
          Number(call.cost) === 0 ? (
            "none"
          ) : (
            "not known"
          )
        ) : (
          <>
            {call.input_tokens.toLocaleString("en-US")} in
            <span className="block">
              {call.output_tokens.toLocaleString("en-US")} out
            </span>
          </>
        )}
      </td>
      <td className={CELL}>
        <span className="font-mono text-xs">{callCost(call.cost)}</span>
        {call.highest && (
          <span className="block text-xs text-dim">
            the most it can be, and counted so
          </span>
        )}
      </td>
    </tr>
  );
}
