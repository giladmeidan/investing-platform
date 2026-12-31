import { expect, test } from "vitest";
import {
  axis,
  day,
  digitsFor,
  inFull,
  inMillions,
  partName,
  percent,
  type Period,
  type Value,
} from "../lib/figures";

const value = (text: string): Value => ({
  ids: [1],
  value: text,
  currency: "USD",
  read_at: "2026-01-01T00:00:00Z",
  report: { form: "10-K", filed_on: "2026-01-01", period_end: null, url: "https://x" },
  stated_until: "2026-01-01",
  corrected: false,
  calculated_from: [],
});

const period = (sales: string): Period => ({
  label: "2025",
  start: "2025-01-01",
  end: "2025-12-31",
  sales: value(sales),
  operating_profit: null,
  net_profit: null,
  operating_cash_flow: null,
  sales_growth: { value: null, why: "missing" },
  operating_margin: { value: null, why: "missing" },
});

test("figures are in millions, with one digit for small companies", () => {
  expect(digitsFor([period("416161000000")])).toBe(0);
  expect(digitsFor([period("1566104000")])).toBe(1);
  expect(digitsFor([])).toBe(1);
  expect(inMillions("416161000000", 0)).toBe("416,161");
  expect(inMillions("1566104000", 1)).toBe("1,566.1");
  expect(inMillions("-93000000", 1)).toBe("−93.0");
  expect(inMillions("-1000", 1)).toBe("0.0");
});

test("the full value is never rounded", () => {
  expect(inFull(value("45042700000.25"))).toBe("USD 45,042,700,000.25");
  expect(inFull(value("-9007199254740993"))).toBe("USD −9,007,199,254,740,993");
});

test("percentages and days", () => {
  expect(percent(0.064255)).toBe("6.4%");
  expect(percent(-0.25)).toBe("−25.0%");
  expect(percent(0.0123, true)).toBe("+1.2%");
  expect(percent(0.0001, true)).toBe("0.0%");
  expect(day("2025-09-27")).toBe("27 Sept 2025");
});

test("an axis has round steps and holds zero and every value", () => {
  expect(axis([416161, 112010])).toEqual([0, 200000, 400000, 600000]);
  expect(axis([-293, 4812])).toEqual([-2000, 0, 2000, 4000, 6000]);
  expect(axis([-5, -80])).toEqual([-100, -80, -60, -40, -20, 0].slice(1));
  expect(axis([0])).toEqual([0]);
});

test("a calculated figure names its two parts", () => {
  const part = (measure: "operating_cash_flow" | "other_income", end: string) => ({
    ...{ id: 1, measure, start: "2025-09-28", end, value: "1" },
    report: value("1").report,
  });
  expect(partName(part("operating_cash_flow", "2026-06-27"))).toBe(
    "9 months to 27 Jun 2026",
  );
  expect(partName(part("operating_cash_flow", "2025-12-27"))).toBe(
    "3 months to 27 Dec 2025",
  );
  expect(partName(part("other_income", "2026-06-27"))).toBe("other income");
});
