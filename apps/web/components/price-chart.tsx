"use client";

import { useState } from "react";
import type { KeyboardEvent, PointerEvent } from "react";
import type { Currency, Span } from "../lib/api";
import { day } from "../lib/figures";
import { money, nearest, type Point, priceAxis, time } from "../lib/prices";

const WIDTH = 640;
const HEIGHT = 240;
const LEFT = 72;
const RIGHT = 12;
const TOP = 14;
const BOTTOM = 30;
const LABELS = 4;

const SHORT = { day: "numeric", month: "short", timeZone: "UTC" } as const;
const LONG = { month: "short", year: "numeric", timeZone: "UTC" } as const;

/** One line of daily prices. The pointer or the arrow keys read a single day. */
export function PriceChart(props: { lines: Point[][]; currency: Currency; span: Span }) {
  const { lines, currency, span } = props;
  const [chosen, choose] = useState<number | null>(null);
  const points = lines.flat();
  const first = points[0];
  const last = points.at(-1);
  if (!first || !last) return null;

  const start = time(first.day);
  const length = time(last.day) - start || 1;
  const ticks = priceAxis(points.map((point) => point.value));
  const low = ticks[0] ?? 0;
  const high = ticks.at(-1) ?? 1;
  const x = (at: number) => LEFT + ((at - start) / length) * (WIDTH - LEFT - RIGHT);
  const y = (value: number) =>
    TOP + ((high - value) / (high - low)) * (HEIGHT - TOP - BOTTOM);
  const path = (line: Point[]) =>
    line
      .map(
        ({ day, value }, place) =>
          `${place ? "L" : "M"}${x(time(day)).toFixed(1)},${y(value).toFixed(1)}`,
      )
      .join("");
  const date = new Intl.DateTimeFormat("en-GB", span === "month" ? SHORT : LONG);

  // Another period or currency can have fewer points than the one chosen before.
  const place = chosen === null ? null : Math.min(chosen, points.length - 1);
  const read = points[place ?? points.length - 1] ?? last;

  function point(event: PointerEvent<SVGSVGElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const across = ((event.clientX - box.left) / box.width) * WIDTH;
    const part = (across - LEFT) / (WIDTH - LEFT - RIGHT);
    choose(nearest(points, start + part * length));
  }
  function press(event: KeyboardEvent) {
    const now = place ?? points.length - 1;
    const to = {
      ArrowLeft: now - 1,
      ArrowDown: now - 1,
      ArrowRight: now + 1,
      ArrowUp: now + 1,
      Home: 0,
      End: points.length - 1,
    }[event.key];
    if (to === undefined) return;
    event.preventDefault();
    choose(Math.max(0, Math.min(points.length - 1, to)));
  }

  const text = "fill-dim font-mono text-[18px] sm:text-[11px]";
  return (
    <figure className="max-w-3xl px-4 pb-4 sm:px-6">
      <figcaption className="mb-2 text-xs text-dim">
        <span className="font-mono text-ink">{money(read.value, currency)}</span> on{" "}
        {day(read.day)}
      </figcaption>
      <div
        role="slider"
        tabIndex={0}
        aria-label="Price per day. The arrow keys go from day to day."
        aria-valuemin={0}
        aria-valuemax={points.length - 1}
        aria-valuenow={place ?? points.length - 1}
        aria-valuetext={`${money(read.value, currency)} on ${day(read.day)}`}
        onKeyDown={press}
        onBlur={() => choose(null)}
      >
        <svg
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          aria-hidden
          className="w-full touch-pan-y"
          onPointerMove={point}
          onPointerDown={point}
          onPointerLeave={() => choose(null)}
        >
          {ticks.map((tick) => (
            <g key={tick}>
              <line
                x1={LEFT}
                x2={WIDTH - RIGHT}
                y1={y(tick)}
                y2={y(tick)}
                className="stroke-line"
              />
              <text x={LEFT - 8} y={y(tick) + 4} textAnchor="end" className={text}>
                {tick.toLocaleString("en-US", { maximumFractionDigits: 4 })}
              </text>
            </g>
          ))}
          {Array.from({ length: LABELS }, (_, number) => {
            const at = start + (length * number) / (LABELS - 1);
            const anchor =
              number === 0 ? "start" : number === LABELS - 1 ? "end" : "middle";
            return (
              <text
                key={number}
                x={x(at)}
                y={HEIGHT - 8}
                textAnchor={anchor}
                className={text}
              >
                {date.format(at)}
              </text>
            );
          })}
          {lines.map((line) => (
            <path
              key={line[0]?.day}
              d={path(line)}
              fill="none"
              strokeWidth={2}
              strokeLinejoin="round"
              strokeLinecap="round"
              className="stroke-chart-1"
            />
          ))}
          {place !== null && (
            <line
              x1={x(time(read.day))}
              x2={x(time(read.day))}
              y1={TOP}
              y2={HEIGHT - BOTTOM}
              className="stroke-faint"
            />
          )}
          <circle
            cx={x(time(read.day))}
            cy={y(read.value)}
            r={4}
            strokeWidth={2}
            className="fill-chart-1 stroke-ground"
          />
        </svg>
      </div>
    </figure>
  );
}
