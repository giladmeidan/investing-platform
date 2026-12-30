// How AI costs are written. They are US dollars, as Anthropic bills them.

/** A sum in dollars and cents. A sum too small for that is said to be so, never shown as zero. */
export function dollars(value: string): string {
  const number = Number(value);
  if (number > 0 && number < 0.01) return "under $0.01";
  return `$${number.toFixed(2)}`;
}

/** What was spent of a limit. It never looks like all of the limit before it is. */
export function spentOf(spent: string, limit: string): string {
  const rounded = dollars(spent);
  const less = Number(spent) < Number(limit);
  return less && rounded === dollars(limit) ? callCost(spent) : rounded;
}

/** One call costs parts of a cent, so it has six digits after the point. */
export function callCost(value: string): string {
  const number = Number(value);
  if (number === 0) return "$0";
  if (number < 0.000001) return "under $0.000001";
  return `$${number.toFixed(6)}`;
}

/** The month that began at this moment, and the day on which the next one begins. In UTC. */
export function monthOf(began: string): { name: string; next: string } {
  const start = new Date(began);
  const next = new Date(Date.UTC(start.getUTCFullYear(), start.getUTCMonth() + 1, 1));
  const write = (date: Date, options: Intl.DateTimeFormatOptions) =>
    new Intl.DateTimeFormat("en-GB", { ...options, timeZone: "UTC" }).format(date);
  return {
    name: write(start, { month: "long", year: "numeric" }),
    next: write(next, { day: "numeric", month: "long" }),
  };
}
