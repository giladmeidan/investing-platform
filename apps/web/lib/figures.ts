// How figures are written on the screen. Nothing is calculated here except the scale.
import type { components } from "./api-types";

export type Period = components["schemas"]["Period"];
export type Value = components["schemas"]["Value"];
export type Part = components["schemas"]["Part"];
export type Ratio = components["schemas"]["Ratio"];
export type ReportLink = components["schemas"]["ReportLink"];

export const MEASURES = [
  ["sales", "Sales"],
  ["operating_profit", "Operating profit"],
  ["net_profit", "Net profit"],
  ["operating_cash_flow", "Operating cash flow"],
] as const;

/** What a calculated figure is made of. A cash flow is one of some months. */
export function partName(part: Part): string {
  if (part.measure === "profit_before_tax") return "profit before tax";
  if (part.measure === "other_income") return "other income";
  const days = (Date.parse(part.end) - Date.parse(part.start)) / 86_400_000;
  return `${Math.round(days / 30.4)} months to ${day(part.end)}`;
}

const MILLION = 1_000_000;

/** Small companies get one digit after the point, large ones none. */
export function digitsFor(periods: Period[]): number {
  const largest = Math.max(
    0,
    ...periods.flatMap((period) =>
      MEASURES.map(([key]) => Math.abs(Number(period[key]?.value ?? 0))),
    ),
  );
  return largest < 10_000 * MILLION ? 1 : 0;
}

export function inMillions(value: string, digits: number): string {
  return plain(Number(value) / MILLION, digits);
}

/** The value as the report gave it, in full. */
export function inFull(value: Value): string {
  const number = new Intl.NumberFormat("en-US", { maximumFractionDigits: 20 });
  return `${value.currency} ${minus(number.format(value.value as `${number}`))}`;
}

/** `signed`: for a change, where a rise gets its plus. */
export function percent(value: number, signed = false): string {
  const text = plain(value * 100, 1);
  return `${signed && value > 0 && text !== "0.0" ? "+" : ""}${text}%`;
}

function plain(value: number, digits: number): string {
  const format = new Intl.NumberFormat("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
    signDisplay: "negative", // never "-0"
  });
  return minus(format.format(value));
}

const minus = (text: string) => text.replace("-", "\u2212");

const DAY = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

export const day = (date: string) => DAY.format(new Date(`${date}T00:00:00Z`));

/** Round steps for an axis that holds all values and zero. */
export function axis(values: number[], steps = 4): number[] {
  const low = Math.min(0, ...values);
  const high = Math.max(0, ...values);
  if (low === high) return [0];
  const rough = (high - low) / steps;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((n) => n * power).find((n) => n >= rough) ?? rough;
  const first = Math.floor(low / step);
  const last = Math.ceil(high / step);
  return Array.from({ length: last - first + 1 }, (_, i) => (first + i) * step);
}
