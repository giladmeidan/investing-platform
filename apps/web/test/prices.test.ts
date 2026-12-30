import { expect, test } from "vitest";
import { choiceOf, money, nearest, priceAxis, time } from "../lib/prices";

test("prices have two digits, and very small ones four", () => {
  expect(money("1234.5", "USD")).toBe("USD 1,234.50");
  expect(money("7.314", "ILS")).toBe("ILS 7.31");
  expect(money("0.3601", "USD")).toBe("USD 0.3601");
  expect(money("0.5", "USD")).toBe("USD 0.50");
});

test("an unknown choice in the address is the default", () => {
  expect(choiceOf({ span: "month", currency: "ILS" })).toEqual({
    span: "month",
    currency: "ILS",
  });
  expect(choiceOf({ span: ["x"], currency: "EUR" })).toEqual({
    span: "year",
    currency: undefined,
  });
});

test("the axis holds every price in round steps, also when they are all the same", () => {
  expect(priceAxis([243.42, 360.83])).toEqual([200, 250, 300, 350, 400]);
  expect(priceAxis([7.1, 7.32])).toEqual([7.1, 7.2, 7.3, 7.4]);
  for (const same of [10, 0.36, 887000]) {
    const ticks = priceAxis([same, same]);
    expect(ticks.length).toBeGreaterThan(1);
    expect(ticks[0]).toBeLessThanOrEqual(same);
    expect(ticks.at(-1)).toBeGreaterThanOrEqual(same);
  }
});

test("the pointer reads the nearest day", () => {
  const points = ["2026-12-01", "2026-12-04", "2026-12-07"].map((day) => ({
    day,
    value: 1,
  }));
  expect(nearest(points, time("2026-12-02"))).toBe(0);
  expect(nearest(points, time("2026-12-03"))).toBe(1);
  expect(nearest(points, time("2027-01-01"))).toBe(2);
});
