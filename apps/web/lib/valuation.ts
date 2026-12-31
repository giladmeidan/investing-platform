// The words around the price against the profit. The numbers come from the API.
import type { components } from "./api-types";
import { day } from "./figures";

type Schemas = components["schemas"];
type WhyNone = NonNullable<Schemas["ValuationPage"]["why"]>;
type Why = NonNullable<Schemas["YearsOfProfit"]["why"]>;

/** Why there is nothing to show at all. */
export const WHY_NONE: Record<WhyNone, string> = {
  no_figures:
    "No profit per share yet. Refresh reads it, if the company gives one figure for all its shares.",
  unsupported:
    "This company reports under IFRS, a set of accounting names this app cannot read yet. So it has no profit per share here.",
  no_prices: "There are no prices yet. Refresh reads them.",
  read_again:
    "The prices were stored before this app kept a list of splits. Refresh reads both.",
  no_cover:
    "Not known yet which share the reports count in, because the first page of the newest report was not read. Refresh reads it.",
  several:
    "Not shown: one share here stands for several of the company's own, or for a part of one. The reports give the profit of one of its own.",
  unknown_share:
    "Not shown: the first page of the newest report does not clearly say what the share on the exchange is. It could stand for several of the company's own.",
  two_kinds:
    "Not shown: the company has several kinds of shares, and nothing shows that the profit in the reports is that of this one.",
  currency:
    "Not shown: the reports are in a currency for which this app has no rate. It knows dollars and shekels.",
};

/** Why one of the numbers is missing. */
export const WHY: Record<Why, string> = {
  loss: "not meaningful: a loss",
  near_zero: "not meaningful: hardly any profit",
  too_few: "not shown: the profit is larger than the price, so a figure may be wrong",
  too_many: "not meaningful: the profit is tiny beside the price",
  no_profit: "profit per share not found",
  old_profit: "not shown: the newest profit is too old",
  no_price: "no price of that time",
  no_rate: "no dollar rate of that day",
  split: "left out, see below",
};

export const ratio = (years: number) => years.toFixed(1);

/** "10 for 1 on 10 Jun 2024" */
export function splitName(split: Schemas["SplitDay"]): string {
  return `${Number(split.new)} for ${Number(split.old)} on ${day(split.day)}`;
}
