import { axis, inMillions, type Period } from "../lib/figures";

const SERIES = [
  ["sales", "Sales", "fill-chart-1", "bg-chart-1"],
  ["net_profit", "Net profit", "fill-chart-2", "bg-chart-2"],
] as const;

const WIDTH = 640;
const HEIGHT = 240;
const LEFT = 88;
const TOP = 20;
const BOTTOM = 28;
const BAR = 24;
const MILLION = 1_000_000;

/** Sales and net profit per year, oldest first. The table below holds the same values. */
export function FiguresChart(props: {
  years: Period[];
  currency: string;
  digits: number;
}) {
  const { currency, digits } = props;
  const years = [...props.years].reverse();
  const millions = (period: Period, key: "sales" | "net_profit") => {
    const value = period[key];
    return value && value.currency === currency ? Number(value.value) / MILLION : null;
  };
  const ticks = axis(
    years.flatMap((year) => SERIES.map(([key]) => millions(year, key) ?? 0)),
  );
  const low = ticks[0] ?? 0;
  const high = ticks.at(-1) ?? 0;
  const y = (value: number) =>
    TOP + ((high - value) / (high - low || 1)) * (HEIGHT - TOP - BOTTOM);
  const slot = (WIDTH - LEFT) / years.length;
  return (
    <figure className="max-w-3xl px-4 py-5 sm:px-6">
      <figcaption className="mb-3 flex flex-wrap gap-x-5 gap-y-1 text-xs text-dim">
        <span>Per financial year, {currency} millions</span>
        {SERIES.map(([key, name, , swatch]) => (
          <span key={key} className="flex items-center gap-1.5">
            <span aria-hidden className={`size-2.5 rounded-[2px] ${swatch}`} />
            {name}
          </span>
        ))}
      </figcaption>
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label="Bars of sales and net profit per financial year. The table below has the same figures."
        className="w-full"
      >
        {ticks.map((tick) => (
          <g key={tick}>
            <line
              x1={LEFT}
              x2={WIDTH}
              y1={y(tick)}
              y2={y(tick)}
              className={tick === 0 ? "stroke-faint" : "stroke-line"}
            />
            <text
              x={LEFT - 8}
              y={y(tick) + 4}
              textAnchor="end"
              className="fill-dim font-mono text-[18px] sm:text-[11px]"
            >
              {tick.toLocaleString("en-US").replace("-", "\u2212")}
            </text>
          </g>
        ))}
        {years.map((year, place) => {
          const middle = LEFT + slot * (place + 0.5);
          return (
            <g key={year.end}>
              {SERIES.map(([key, name, fill], side) => {
                const value = millions(year, key);
                const x = middle + (side === 0 ? -BAR - 1 : 1);
                if (value === null) {
                  return (
                    <text
                      key={key}
                      x={x + BAR / 2}
                      y={y(0) - 4}
                      textAnchor="middle"
                      className="fill-dim text-[18px] sm:text-[11px]"
                    >
                      ?<title>{`${name} ${year.label}: not reported`}</title>
                    </text>
                  );
                }
                return (
                  <path key={key} d={bar(x, y(0), y(value))} className={fill}>
                    <title>
                      {`${name} ${year.label}: ${currency} ${inMillions(year[key]?.value ?? "", digits)} million`}
                    </title>
                  </path>
                );
              })}
              <text
                x={middle}
                y={HEIGHT - 8}
                textAnchor="middle"
                className="fill-dim font-mono text-[18px] sm:text-[11px]"
              >
                {year.label}
              </text>
            </g>
          );
        })}
      </svg>
    </figure>
  );
}

/** Square at zero, round at the end that carries the value. */
function bar(x: number, zero: number, end: number): string {
  const round = Math.min(4, Math.abs(zero - end));
  const inside = end < zero ? end + round : end - round;
  return `M${x},${zero}V${inside}Q${x},${end} ${x + round},${end}H${x + BAR - round}Q${x + BAR},${end} ${x + BAR},${inside}V${zero}Z`;
}
