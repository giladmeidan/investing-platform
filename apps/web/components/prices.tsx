import Link from "next/link";
import type { ReactNode } from "react";
import type { Currency, Span } from "../lib/api";
import { day, percent } from "../lib/figures";
import { money, type Prices as Data, SPANS } from "../lib/prices";
import { Old } from "./old";
import { PriceChart } from "./price-chart";
import { Time } from "./time";

type Reading = NonNullable<Data["reading"]>;
type Last = NonNullable<Data["last"]>;

const FAILED: Record<NonNullable<Reading["problem"]>, string> = {
  unreachable: "The price source did not answer in time. Try again later.",
  refused: "The price source refused the request. Wait a while before trying again.",
  unknown_ticker:
    "The price source has no prices under this ticker. If the ticker is wrong, correct it in your company list, then run make start.",
  odd: "The price source's answer could not be used, so nothing of it was kept.",
};

/** The share's price today and over time. `linkTo` gives this page with another choice. */
export function Prices(props: {
  prices: Data;
  span: Span;
  linkTo: (span: Span, currency: Currency) => string;
}) {
  const { prices, span, linkTo } = props;
  const {
    reading,
    rate_reading: rateReading,
    last,
    currency,
    own_currency: own,
  } = prices;
  const converted = currency !== own;
  return (
    <section aria-label="Share price" className="border-b border-line">
      {reading?.problem && (
        <Failed what="price refresh" reading={reading}>
          {FAILED[reading.problem]}
        </Failed>
      )}
      {converted && rateReading?.problem && (
        <Failed what="dollar rate refresh" reading={rateReading}>
          {last
            ? "The conversion uses the rates from before."
            : "Without a rate there is no conversion."}
        </Failed>
      )}
      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 pt-5 pb-2 sm:px-6">
        <h2 className="text-sm font-semibold">Share price</h2>
        {currency && (
          <div className="flex flex-wrap gap-x-6 gap-y-2">
            <Choices
              label="Currency"
              now={currency}
              options={(["USD", "ILS"] as const).map((one) => [
                one,
                one,
                linkTo(span, one),
              ])}
            />
            <Choices
              label="Period"
              now={span}
              options={SPANS.map(([one, name]) => [one, name, linkTo(one, currency)])}
            />
          </div>
        )}
      </div>
      {currency && last ? (
        <>
          <Today last={last} currency={currency} />
          <PriceChart lines={prices.lines} currency={currency} span={span} />
        </>
      ) : (
        <p className="px-4 pb-4 text-sm text-dim sm:px-6">
          {currency
            ? "There is no dollar rate for the last price yet. Refresh reads it."
            : "No prices yet. Refresh reads them, which takes a few seconds."}
        </p>
      )}
      {reading?.read_at && (
        <p className="max-w-[80ch] px-4 pb-4 text-xs text-dim sm:px-6">
          Prices when the market closed, adjusted for splits and not for dividends. From{" "}
          {reading.source}, which calls this share {reading.name}, read{" "}
          <Time at={reading.read_at} />.
          {converted &&
            " Each day is converted at that day's rate, or the last one before it."}
          {prices.cut &&
            " Older prices are left out: the source gives them in another unit, or from before a split."}
        </p>
      )}
    </section>
  );
}

function Today({ last, currency }: { last: Last; currency: Currency }) {
  return (
    <div className="flex flex-wrap items-end gap-x-8 gap-y-3 px-4 pb-4 sm:px-6">
      <p>
        <span className="font-mono text-2xl">{money(last.value, currency)}</span>
        {last.old && <Old />}
        <span className="block text-xs text-dim">
          on {day(last.day)}
          {last.rate &&
            `, at ${Number(last.rate.value).toFixed(4)} shekels a dollar of ${day(last.rate.day)}`}
        </span>
      </p>
      <dl className="flex flex-wrap gap-x-8 gap-y-3 text-sm">
        {(
          [
            ["Day", last.day_change],
            ["Month", last.month_change],
            ["Year", last.year_change],
          ] as const
        ).map(([name, change]) => (
          <div key={name}>
            <dt className="text-xs text-dim">{name}</dt>
            {change.value === null || !change.since ? (
              <dd className="text-xs leading-6 text-dim">not enough history</dd>
            ) : (
              <dd>
                <span className={`font-mono ${colourOf(percent(change.value, true))}`}>
                  {percent(change.value, true)}
                </span>
                <span className="block text-xs text-dim">since {day(change.since)}</span>
              </dd>
            )}
          </div>
        ))}
      </dl>
    </div>
  );
}

/** By what is written: a change that rounds to nothing is neither good nor bad. */
const colourOf = (change: string) =>
  change.startsWith("+") ? "text-good" : change.startsWith("\u2212") ? "text-bad" : "";

function Choices<Name extends string>(props: {
  label: string;
  now: Name;
  options: (readonly [Name, string, string])[];
}) {
  return (
    <nav aria-label={props.label} className="flex text-xs">
      {props.options.map(([name, text, href]) => (
        <Link
          key={name}
          href={href}
          scroll={false}
          prefetch={false}
          aria-current={name === props.now ? "true" : undefined}
          className="-ml-px border border-line px-2.5 py-1 text-dim first:ml-0 first:rounded-l-sm last:rounded-r-sm hover:text-ink aria-[current]:bg-raised aria-[current]:text-ink"
        >
          {text}
        </Link>
      ))}
    </nav>
  );
}

function Failed(props: { what: string; reading: Reading; children: ReactNode }) {
  const { what, reading, children } = props;
  return (
    <p
      role="status"
      className="border-b border-bad/40 bg-bad/10 px-4 py-2 text-sm sm:px-6"
    >
      <strong className="font-semibold text-bad">
        The {what}
        {reading.tried_at && (
          <>
            {" of "}
            <Time at={reading.tried_at} />
          </>
        )}{" "}
        failed.
      </strong>{" "}
      {children}{" "}
      {reading.read_at && (
        <>
          What you see is from <Time at={reading.read_at} />.
        </>
      )}
    </p>
  );
}
