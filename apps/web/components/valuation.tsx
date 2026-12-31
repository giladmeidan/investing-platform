import type { ReactNode } from "react";
import type { components } from "../lib/api-types";
import { day } from "../lib/figures";
import { money } from "../lib/prices";
import { ratio, splitName, WHY, WHY_NONE } from "../lib/valuation";
import { Old } from "./old";

type Data = components["schemas"]["ValuationPage"];
type Row = components["schemas"]["YearsOfProfit"];

/** How many years of profit the price is, today and at the end of the last years. */
export function Valuation({ valuation }: { valuation: Data }) {
  const { why, today, past, lowest, highest, unsure } = valuation;
  return (
    <section aria-label="Price against profit" className="border-b border-line">
      <h2 className="px-4 pt-5 pb-2 text-sm font-semibold sm:px-6">
        Price against profit
      </h2>
      {why || !today ? (
        <p className="max-w-[80ch] px-4 pb-4 text-sm text-dim sm:px-6">
          {WHY_NONE[why ?? "no_figures"]}
        </p>
      ) : (
        <>
          <div className="flex flex-wrap items-end gap-x-8 gap-y-3 px-4 pb-4 sm:px-6">
            <p>
              {today.years === null ? (
                <span className="text-sm">{WHY[today.why ?? "no_profit"]}</span>
              ) : (
                <>
                  <span className="font-mono text-2xl">{ratio(today.years)}</span>{" "}
                  <span className="text-sm">years of profit</span>
                </>
              )}
              <span className="block text-xs text-dim">
                {today.price && `the price of ${day(today.price.day)}`}
                {today.price?.old && <Old />}
                {today.price && ` against the profit of ${today.label}`}
              </span>
            </p>
            {lowest !== null && highest !== null && (
              <dl className="flex flex-wrap gap-x-8 gap-y-3 text-sm">
                <Edge name="Lowest" value={lowest} past={past} />
                <Edge name="Highest" value={highest} past={past} />
              </dl>
            )}
          </div>
          <div
            className="overflow-x-auto"
            tabIndex={0}
            role="region"
            aria-label="Price against profit, table"
          >
            <table className="w-full text-sm">
              <thead className="border-y border-line bg-panel text-xs text-dim">
                <tr>
                  {["Year", "Price", "Profit per share", "Years of profit"].map(
                    (name, at) => (
                      <th
                        key={name}
                        scope="col"
                        className={`${CELL} font-medium ${at > 0 ? "text-right" : "text-left"}`}
                      >
                        {name}
                      </th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody>
                <Line name="Today" row={today} />
                {past.map((row) => (
                  <Line key={row.label} name={`End of ${row.label}`} row={row} />
                ))}
              </tbody>
            </table>
          </div>
          <div className="max-w-[80ch] space-y-2 px-4 py-3 text-sm text-dim sm:px-6">
            {unsure.length > 0 && (
              <p className="text-ink">
                Something like a split happened on {unsure.map(day).join(" and ")}, and
                this app cannot match it to the reports for certain. Often the company
                gave away a part of itself then. So the years before it have no number.
              </p>
            )}
            <p>
              The price divided by the profit of one share, often called P/E. Calculated
              by this app from the two beside it. The profit is the one of that financial
              year in the reports, and counts the shares that options can still become
              (&quot;diluted&quot;). At the end of a year it was not published yet. Prices
              are adjusted for splits, so an older profit per share is too.
            </p>
          </div>
        </>
      )}
    </section>
  );
}

const CELL = "px-3 py-1.5 align-top first:pl-4 last:pr-4 sm:first:pl-6 sm:last:pr-6";

function Edge(props: { name: string; value: number; past: Row[] }) {
  const { name, value, past } = props;
  const known = past.filter((row) => row.years !== null).length;
  return (
    <div>
      <dt className="text-xs text-dim">
        {name} of {known === past.length ? `the last ${known} years` : `${known} years`}
      </dt>
      <dd>
        <span className="font-mono">{ratio(value)}</span>
        <span className="block text-xs text-dim">
          end of {past.find((row) => row.years === value)?.label}
        </span>
      </dd>
    </div>
  );
}

function Line({ name, row }: { name: string; row: Row }) {
  const { price, profit } = row;
  return (
    <tr className="border-b border-line hover:bg-raised">
      <th scope="row" className={`${CELL} text-left font-normal whitespace-nowrap`}>
        {name}
        {row.year_end && name !== "Today" && (
          <Small>{day(price?.day ?? row.year_end)}</Small>
        )}
        {price && name === "Today" && <Small>{day(price.day)}</Small>}
      </th>
      <td className={`${CELL} text-right`}>
        {price ? (
          <>
            <span className="font-mono whitespace-nowrap">
              {money(price.value, price.currency)}
            </span>
            {price.old && <Old />}
            {price.rate && (
              <Small>
                at {Number(price.rate.value).toFixed(4)} shekels a dollar of{" "}
                {day(price.rate.day)}
              </Small>
            )}
          </>
        ) : (
          <Missing>no price</Missing>
        )}
      </td>
      <td className={`${CELL} text-right`}>
        {profit ? (
          <PerShare profit={profit} label={row.label} />
        ) : (
          <Missing>not found</Missing>
        )}
      </td>
      <td className={`${CELL} text-right`}>
        {row.years === null ? (
          <Missing>{WHY[row.why ?? "no_profit"]}</Missing>
        ) : (
          <span className="font-mono">{ratio(row.years)}</span>
        )}
      </td>
    </tr>
  );
}

function PerShare({
  profit,
  label,
}: {
  profit: NonNullable<Row["profit"]>;
  label: string;
}) {
  const { report, splits } = profit;
  const stated = (
    <a
      href={report.url}
      target="_blank"
      rel="noreferrer"
      title={`From the ${report.form} of ${day(report.filed_on)}`}
      className="font-mono whitespace-nowrap underline decoration-faint underline-offset-4 hover:decoration-accent"
    >
      {money(profit.value, profit.currency)}
    </a>
  );
  return (
    <>
      {splits.length === 0 ? (
        stated
      ) : (
        <span className="font-mono whitespace-nowrap">
          {money(profit.today, profit.currency)}
        </span>
      )}
      <Small>
        of {label}
        {splits.length > 0 && (
          <>
            : {stated} in the report, before {splits.map(splitName).join(" and ")}
          </>
        )}
        {profit.corrected && <span className="text-accent"> corrected</span>}
      </Small>
    </>
  );
}

const Small = ({ children }: { children: ReactNode }) => (
  <span className="block text-xs text-dim">{children}</span>
);

const Missing = ({ children }: { children: ReactNode }) => (
  <span className="text-xs text-dim">{children}</span>
);
