// How prices are written and where they stand in the chart. Nothing about the price is calculated.
import type { components } from "./api-types";
import type { Currency, Span } from "./api";

export type Prices = components["schemas"]["PricePage"];
export type Point = components["schemas"]["Point"];

export const SPANS: [Span, string][] = [
  ["month", "1 month"],
  ["year", "1 year"],
  ["five_years", "5 years"],
];

/** Prices below 1 keep four digits after the point, all others two. */
export function money(value: string | number, currency: Currency): string {
  const digits = Number(value) < 1 ? 4 : 2;
  const format = new Intl.NumberFormat("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: digits,
  });
  return `${currency} ${format.format(Number(value))}`;
}

/** What the address asks for; anything unknown is the default. */
export function choiceOf(asked: { span?: unknown; currency?: unknown }) {
  const span = SPANS.find(([name]) => name === asked.span)?.[0] ?? "year";
  const currency = (["USD", "ILS"] as const).find((name) => name === asked.currency);
  return { span, currency };
}

/** Round steps around the prices. It need not start at zero: a line shows change, not size. */
export function priceAxis(values: number[], steps = 4): number[] {
  const low = Math.min(...values);
  const high = Math.max(...values);
  const rough = (high - low || high) / steps;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((n) => n * power).find((n) => n >= rough) ?? rough;
  const first = Math.floor(low / step + 1e-9);
  const last = Math.max(Math.ceil(high / step - 1e-9), first + 1);
  return Array.from({ length: last - first + 1 }, (_, i) =>
    Number(((first + i) * step).toPrecision(12)),
  );
}

export const time = (day: string) => Date.parse(`${day}T00:00:00Z`);

/** The place of the point nearest to a moment. The points are in order. */
export function nearest(points: Point[], at: number): number {
  let best = 0;
  points.forEach((point, place) => {
    const closest = points[best];
    if (closest && Math.abs(time(point.day) - at) < Math.abs(time(closest.day) - at)) {
      best = place;
    }
  });
  return best;
}
