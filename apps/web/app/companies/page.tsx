import Link from "next/link";
import { Retry } from "../../components/retry";
import { Old } from "../../components/old";
import { Reading, Screen } from "../../components/screen";
import { read } from "../../lib/api";
import type { components } from "../../lib/api-types";
import { day, percent } from "../../lib/figures";
import { money } from "../../lib/prices";
import { statusEveryMs } from "../../lib/settings";

export const metadata = { title: "Companies" };

type Company = components["schemas"]["CompanyRow"];

const MARKET: Record<Company["market"], string> = { US: "US", IL: "Israel" };

const WIDE_ONLY = "hidden sm:table-cell";

export default async function Page() {
  const companies = await read("/companies");
  if (!companies.ok) {
    return (
      <Screen title="Companies">
        <Reading>
          <p>
            {companies.problem === "database"
              ? "The company list cannot be read, because the database is not answering."
              : "The company list cannot be read, because the app's API is not answering."}{" "}
            It will appear here by itself when that works again.
          </p>
        </Reading>
        <Retry everyMs={statusEveryMs()} />
      </Screen>
    );
  }
  const { length } = companies.data;
  return (
    <Screen title="Companies" fact={`${length} on the list`}>
      {length === 0 ? (
        <Reading>
          <p>
            There are no companies yet. Run <code className="font-mono">make start</code>{" "}
            to take in your list.
          </p>
        </Reading>
      ) : (
        <CompanyTable companies={companies.data} />
      )}
    </Screen>
  );
}

function CompanyTable({ companies }: { companies: Company[] }) {
  const cell =
    "py-1.5 pr-3 align-top first:pl-4 last:pr-4 sm:pr-6 sm:first:pl-6 sm:last:pr-6";
  return (
    <table className="w-full text-sm">
      <thead className="text-left text-xs text-dim">
        <tr className="border-b border-line bg-panel">
          {["Ticker", "Company", "Last price", "Market", "Reports to the SEC"].map(
            (name) => (
              <th
                key={name}
                scope="col"
                className={`${cell} font-medium ${name === "Market" ? WIDE_ONLY : ""}`}
              >
                {name}
              </th>
            ),
          )}
        </tr>
      </thead>
      <tbody>
        {companies.map((company) => (
          <tr key={company.ticker} className="border-b border-line hover:bg-raised">
            <td className={`${cell} font-mono font-medium text-accent`}>
              <Link
                href={`/companies/${encodeURIComponent(company.ticker)}`}
                className="underline decoration-accent/40 underline-offset-4 hover:decoration-accent"
              >
                {company.ticker}
              </Link>
            </td>
            <th scope="row" className={`${cell} text-left font-normal`}>
              {company.name}
            </th>
            <td className={cell}>
              <Price price={company.price ?? null} />
            </td>
            <td className={`${cell} ${WIDE_ONLY} text-dim`}>{MARKET[company.market]}</td>
            <td className={`${cell} text-dim`}>
              <Reports reports={company.reports} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Price({ price }: { price: NonNullable<Company["price"]> | null }) {
  if (!price) return <span className="text-xs text-dim">none yet</span>;
  const { value, since } = price.day_change;
  return (
    <>
      <span className="font-mono whitespace-nowrap">
        {money(price.value, price.currency)}
      </span>
      {price.old && <Old />}
      <span className="block text-xs text-dim">
        {value === null ? (
          "no day change"
        ) : (
          <span title={since ? `since ${day(since)}` : undefined}>
            {percent(value, true)}
          </span>
        )}{" "}
        <span className="inline-block">on {day(price.day)}</span>
        {price.problem && <span className="block text-bad">last refresh failed</span>}
      </span>
    </>
  );
}

function Reports({ reports }: { reports: Company["reports"] }) {
  if (reports === "domestic") return "Every quarter";
  if (reports === "foreign") return "Once a year";
  return (
    <>
      <span className="mr-2 rounded-sm border border-accent/50 px-1.5 py-px text-xs text-accent">
        Limited
      </span>
      <span className="inline-block">None, so prices and news only</span>
    </>
  );
}
