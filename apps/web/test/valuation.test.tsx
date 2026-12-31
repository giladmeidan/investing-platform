// The price against the profit on a company's page, as the server writes it. All invented.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { Valuation } from "../components/valuation";
import { WHY_NONE } from "../lib/valuation";

type Data = Parameters<typeof Valuation>[0]["valuation"];
type Row = Data["past"][number];

const report = {
  form: "10-K",
  filed_on: "2024-02-20",
  period_end: "2023-12-31",
  url: "https://www.sec.gov/one.htm",
};
const profit = {
  ...{ value: "20", currency: "USD" as const, report, corrected: false, today: "2" },
  splits: [{ day: "2024-06-10", new: "10", old: "1" }],
};
const row = (label: string, years: number | null, more: Partial<Row> = {}): Row => ({
  ...{ label, year_end: `${label}-12-31`, years, why: null, profit },
  price: { value: "40", currency: "USD", day: `${label}-12-30`, old: false, rate: null },
  ...more,
});
const shown = (data: Partial<Data>) =>
  renderToStaticMarkup(
    <Valuation
      valuation={{
        ...{
          why: null,
          today: row("2025", 25),
          past: [row("2025", 20), row("2024", 15)],
        },
        ...{ lowest: 15, highest: 20, unsure: [], ...data },
      }}
    />,
  );
const words = (page: string) => page.replace(/<[^>]*>/g, " ").replace(/\s+/g, " ");

test("each number stands beside the price, the profit and the split it is made of", () => {
  const page = shown({});
  expect(words(page)).toContain("25.0 years of profit");
  expect(words(page)).toContain("Lowest of the last 2 years 15.0 end of 2024");
  expect(words(page)).toMatch(
    /End of 2024 30 Dec 2024 USD 40\.00 USD 2\.00 of 2024: USD 20\.00 in the report, before 10 for 1 on 10 Jun 2024 15\.0/,
  );
  expect(page).toContain(`<a href="${report.url}" target="_blank" rel="noreferrer"`);
});

test("without a number there are words, and never a zero", () => {
  const lost = row("2024", null, { why: "loss" });
  const page = words(
    shown({
      today: row("2025", null, { why: "old_profit" }),
      past: [
        row("2025", null, { why: "split" }),
        lost,
        row("2023", null, { why: "no_profit", profit: null, price: null }),
      ],
      ...{ lowest: null, highest: null, unsure: ["2025-03-03"] },
    }),
  );
  expect(page).toContain("the newest profit is too old");
  expect(page).toContain("not meaningful: a loss");
  expect(page).toContain("no price not found profit per share not found");
  expect(page).toContain("Something like a split happened on 3 Mar 2025");
  expect(page).not.toMatch(/Lowest|\b0\.0\b|NaN/);
});

test("a share that the profit is not for has no table", () => {
  const page = shown({ why: "several", today: null, past: [] });
  expect(words(page)).toContain(WHY_NONE.several.replace("'", "&#x27;"));
  expect(page).not.toContain("<table");
});
