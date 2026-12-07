/**
 * Small, dependency-free charts in the app's tokens. Ink for counts, red only for the
 * high-risk part, a hover/focus tooltip, and a table view under every column chart.
 */
import { useState, type CSSProperties, type ReactNode } from "react";
import { Link } from "react-router";
import { formatCompact, niceTicks } from "../lib/chart";
import { formatNumber, formatPercent } from "../lib/format";
import { LEVELS, type LevelCode } from "../lib/platform";
import { CountUp } from "./CountUp";
import { LevelMeter } from "./RiskLevel";
import { cx } from "./ui/cx";

export interface BarItem {
  key: string | number;
  label: ReactNode;
  value: number;
  /** Text shown at the bar's end (defaults to the value). */
  display?: ReactNode;
  sub?: ReactNode;
  to?: string;
  title?: string;
}

/** Horizontal bars, largest first as given. */
export function BarList({
  items,
  max,
  empty = "Asnjë e dhënë.",
  tone = "ink",
  columns = false,
}: {
  items: BarItem[];
  max?: number;
  empty?: string;
  /** "risk" draws the bars red: only for counts of fired indicators or high-risk tenders. */
  tone?: "ink" | "risk";
  /** A long list given the whole row: two columns from lg, read top to bottom (1–5, then 6–10). */
  columns?: boolean;
}) {
  if (items.length === 0) return <p className="text-base text-muted">{empty}</p>;
  const top = max ?? Math.max(...items.map((i) => i.value), 0);
  const split = columns && items.length > 4;
  return (
    <ul
      className={cx("space-y-3.5", split && "lg:columns-2 lg:gap-x-12 lg:space-y-0")}
      data-columns={split || undefined}
    >
      {items.map((i, k) => (
        <li key={i.key} className={cx("group", split && "lg:break-inside-avoid lg:pb-3.5")} title={i.title}>
          <div className="flex items-baseline justify-between gap-3 text-base">
            <span className="min-w-0">
              {i.to ? (
                <Link to={i.to} className="link">
                  {i.label}
                </Link>
              ) : (
                i.label
              )}
            </span>
            <span className="shrink-0 text-sm font-semibold">
              {i.display ?? formatNumber(i.value)}
            </span>
          </div>
          <div className="mt-1.5 h-2 bg-track">
            <div
              data-reveal="x"
              className={cx("h-2 origin-left", tone === "risk" ? "bg-risk" : "bg-chart")}
              style={{ width: `${top > 0 ? Math.max(1, (i.value / top) * 100) : 0}%`, "--i": k } as CSSProperties}
            />
          </div>
          {i.sub && <p className="mt-1 text-sm text-muted">{i.sub}</p>}
        </li>
      ))}
    </ul>
  );
}

export interface Column {
  key: string | number;
  label: string;
  value: number;
  /** Part of the value drawn in red at the foot of the column (e.g. high-risk tenders). */
  highlight?: number;
  /** Too little data to judge: drawn grey, still shown (never hidden). */
  muted?: boolean;
  /** Stands out (e.g. an unusual year): drawn red with a ▲ above, and said in its label. */
  marked?: boolean;
  tooltip: ReactNode;
}

/** Vertical columns (e.g. one per year) with a hover tooltip and a table view. */
export function ColumnChart({
  columns,
  label,
  table,
  highlightLabel,
  height = "h-44",
  scaleTop,
  tick = formatCompact,
  format = (v: number) => formatNumber(v),
  markedLabel = "i pazakontë",
}: {
  columns: Column[];
  label: string;
  table: { head: string[]; rows: ReactNode[][] };
  highlightLabel?: string;
  height?: string;
  /** A fixed top of the scale (e.g. 1 for shares, 100 for scores) instead of the data's. */
  scaleTop?: number;
  tick?: (v: number) => string;
  /** A column's value in words, for its label. */
  format?: (v: number) => string;
  /** Words added to a marked column's label for screen readers. */
  markedLabel?: string;
}) {
  const [hover, setHover] = useState<number | null>(null);
  if (columns.length === 0) return <p className="text-base text-muted">Asnjë e dhënë.</p>;
  const max = Math.max(...columns.map((c) => c.value), scaleTop ?? 0, 0);
  const ticks = niceTicks(max);
  const top = ticks[ticks.length - 1] || 1;
  const h = hover === null ? null : columns[hover];
  const stacked = highlightLabel !== undefined;
  return (
    <div className="space-y-3">
      {stacked && (
        <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block size-3 bg-chart-soft" aria-hidden="true" /> Të gjithë
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block size-3 bg-risk" aria-hidden="true" /> {highlightLabel}
          </span>
        </p>
      )}
      <div className="relative" role="img" aria-label={label}>
        <div className="flex">
          <div className="relative mr-2 w-11 shrink-0 text-right text-xs text-muted">
            {ticks.map((t) => (
              <span
                key={t}
                className="absolute right-0 -translate-y-1/2"
                style={{ top: `${(1 - t / top) * 100}%` }}
              >
                {tick(t)}
              </span>
            ))}
            <div className={height} />
          </div>
          <div className={cx("relative flex-1", height)}>
            {ticks.map((t) => (
              <div
                key={t}
                className={cx("absolute inset-x-0 border-t", t === 0 ? "border-rule" : "border-border")}
                style={{ top: `${(1 - t / top) * 100}%` }}
              />
            ))}
            <div className="absolute inset-0 flex items-end gap-[3px]">
              {columns.map((c, idx) => (
                <div
                  key={c.key}
                  className="flex h-full flex-1 cursor-default items-end justify-center outline-offset-0"
                  onMouseEnter={() => setHover(idx)}
                  onMouseLeave={() => setHover(null)}
                  onFocus={() => setHover(idx)}
                  onBlur={() => setHover(null)}
                  tabIndex={0}
                  aria-label={`${c.label}: ${format(c.value)}${
                    stacked ? `, ${highlightLabel?.toLowerCase()} ${formatNumber(c.highlight ?? 0)}` : ""
                  }${c.marked ? `, ${markedLabel}` : ""}`}
                >
                  <div
                    data-reveal="y"
                    className={cx(
                      "relative flex w-full max-w-9 origin-bottom flex-col justify-end transition-opacity",
                      hover !== null && hover !== idx && "opacity-55",
                    )}
                    style={{ height: `${(c.value / top) * 100}%`, "--i": idx } as CSSProperties}
                  >
                    {c.marked && (
                      <span
                        className="absolute -top-4 left-1/2 -translate-x-1/2 text-[0.7rem] leading-none text-risk"
                        aria-hidden="true"
                      >
                        ▲
                      </span>
                    )}
                    {stacked ? (
                      <>
                        <div className="w-full flex-1 bg-chart-soft" />
                        <div
                          className="w-full border-t-2 border-surface bg-risk"
                          style={{ height: `${c.value > 0 ? ((c.highlight ?? 0) / c.value) * 100 : 0}%` }}
                        />
                      </>
                    ) : (
                      <div
                        className={cx("h-full w-full", c.marked ? "bg-risk" : c.muted ? "bg-border dark:bg-chart-soft/70" : "bg-chart")}
                        data-muted={c.muted || undefined}
                        data-marked={c.marked || undefined}
                      />
                    )}
                  </div>
                </div>
              ))}
            </div>
            {h && hover !== null && (
              <div
                className="pointer-events-none absolute -top-2 z-10 -translate-x-1/2 -translate-y-full border border-rule bg-surface px-3 py-2 text-sm whitespace-nowrap shadow-lg"
                style={{ left: `${Math.min(85, Math.max(15, ((hover + 0.5) / columns.length) * 100))}%` }}
              >
                {h.tooltip}
              </div>
            )}
          </div>
        </div>
        <div className="mt-1.5 ml-13 flex gap-[3px] text-xs text-muted">
          {columns.map((c, idx) => (
            <span key={c.key} className="flex-1 text-center">
              {columns.length > 8 && idx % 3 !== 0 ? "" : c.label}
            </span>
          ))}
        </div>
      </div>
      <TableView head={table.head} rows={table.rows} />
    </div>
  );
}

export function TableView({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  return (
    <details className="text-sm">
      <summary className="inline-flex cursor-pointer items-center gap-1 font-semibold text-muted hover:text-text">
        <span aria-hidden="true">+</span> Shiko si tabelë
      </summary>
      {/* inline-size containment: an open table scrolls inside its box and never widens the
          column (or the page) it sits in. */}
      <div className="mt-2 max-h-72 overflow-auto border border-border [contain:inline-size]">
        <table className="w-full text-left">
          <thead className="sticky top-0 bg-surface-2 text-muted">
            <tr>
              {head.map((x) => (
                <th key={x} className="px-3 py-2 font-semibold">
                  {x}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border bg-surface">
            {rows.map((r, i) => (
              <tr key={i}>
                {r.map((c, j) => (
                  <td key={j} className="px-3 py-1.5">
                    {c}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

/** One whole split by risk level: a segmented bar with a legend that names each part. */
export function LevelBar({ levels }: { levels: Partial<Record<LevelCode, number>> }) {
  const total = LEVELS.reduce((s, l) => s + (levels[l.code] ?? 0), 0);
  if (total === 0) return <p className="text-base text-muted">Pa rezultate rreziku.</p>;
  const parts = [...LEVELS].reverse();
  return (
    <div className="space-y-3">
      <div className="flex h-7 gap-[2px] overflow-hidden" data-reveal="x">
        {parts.map((l) => {
          const n = levels[l.code] ?? 0;
          return n > 0 ? (
            <div
              key={l.code}
              className={l.bar}
              style={{ width: `${(n / total) * 100}%` }}
              title={`${l.label}: ${formatNumber(n)} (${formatPercent(n / total)})`}
            />
          ) : null;
        })}
      </div>
      <ul className="space-y-1 text-base">
        {parts.map((l) => (
          <li key={l.code} className="flex items-center gap-2">
            <span className={cx("inline-flex items-center gap-1.5 font-bold", l.text)}>
              <LevelMeter level={l.code} />
              {l.label}
            </span>
            <span className="text-muted">
              {formatNumber(levels[l.code] ?? 0)} ({formatPercent((levels[l.code] ?? 0) / total)})
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function StatTile({
  label,
  value,
  hint,
  decimals = 0,
}: {
  label: ReactNode;
  /** A number counts up when it appears; anything else is shown as given. */
  value: ReactNode;
  hint?: ReactNode;
  decimals?: number;
}) {
  return (
    <div className="border-t-2 border-rule pt-3">
      <p className="text-sm font-semibold text-muted">{label}</p>
      <p className="mt-1 text-2xl font-extrabold tracking-tight sm:text-3xl">
        {typeof value === "number" ? <CountUp value={value} decimals={decimals} /> : value}
      </p>
      {hint && <p className="mt-1 text-sm text-muted">{hint}</p>}
    </div>
  );
}
