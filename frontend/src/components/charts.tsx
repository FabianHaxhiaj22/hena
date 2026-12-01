/**
 * Small, dependency-free charts in the app's tokens. One series each (so no legend box:
 * the card title names it), thin bars with a rounded data end, values in text colours,
 * a hover tooltip, and a table view for every chart.
 */
import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { formatCompact, niceTicks } from "../lib/chart";
import { formatNumber, formatPercent } from "../lib/format";
import { LEVELS, type LevelCode } from "../lib/platform";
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
}: {
  items: BarItem[];
  max?: number;
  empty?: string;
}) {
  if (items.length === 0) return <p className="text-sm text-muted">{empty}</p>;
  const top = max ?? Math.max(...items.map((i) => i.value), 0);
  return (
    <ul className="space-y-2.5">
      {items.map((i) => (
        <li key={i.key} className="group text-sm" title={i.title}>
          <div className="flex items-baseline justify-between gap-3">
            <span className="min-w-0 truncate">
              {i.to ? (
                <Link to={i.to} className="text-primary underline-offset-2 hover:underline">
                  {i.label}
                </Link>
              ) : (
                i.label
              )}
            </span>
            <span className="shrink-0 text-xs text-muted tabular-nums">
              {i.display ?? formatNumber(i.value)}
            </span>
          </div>
          <div className="mt-1 h-2 rounded-r-full bg-surface-2">
            <div
              className="h-2 rounded-r-full bg-primary/80 transition-colors group-hover:bg-primary"
              style={{ width: `${top > 0 ? Math.max(1, (i.value / top) * 100) : 0}%` }}
            />
          </div>
          {i.sub && <p className="mt-0.5 text-xs text-muted">{i.sub}</p>}
        </li>
      ))}
    </ul>
  );
}

export interface Column {
  key: string | number;
  label: string;
  value: number;
  tooltip: ReactNode;
}

/** Vertical columns (e.g. one per year) with a hover tooltip and a table view. */
export function ColumnChart({
  columns,
  label,
  table,
}: {
  columns: Column[];
  label: string;
  table: { head: string[]; rows: ReactNode[][] };
}) {
  const [hover, setHover] = useState<number | null>(null);
  if (columns.length === 0) return <p className="text-sm text-muted">Asnjë e dhënë.</p>;
  const max = Math.max(...columns.map((c) => c.value), 0);
  const ticks = niceTicks(max);
  const top = ticks[ticks.length - 1] || 1;
  const h = hover === null ? null : columns[hover];
  return (
    <div className="space-y-3">
      <div className="relative" role="img" aria-label={label}>
        <div className="flex">
          <div className="relative mr-2 w-10 shrink-0 text-right text-[11px] text-muted tabular-nums">
            {ticks.map((t) => (
              <span
                key={t}
                className="absolute right-0 -translate-y-1/2"
                style={{ top: `${(1 - t / top) * 100}%` }}
              >
                {formatCompact(t)}
              </span>
            ))}
            <div className="h-40" />
          </div>
          <div className="relative h-40 flex-1">
            {ticks.map((t) => (
              <div
                key={t}
                className="absolute inset-x-0 border-t border-border"
                style={{ top: `${(1 - t / top) * 100}%` }}
              />
            ))}
            <div className="absolute inset-0 flex items-end gap-[2px]">
              {columns.map((c, idx) => (
                <div
                  key={c.key}
                  className="flex h-full flex-1 cursor-default items-end justify-center"
                  onMouseEnter={() => setHover(idx)}
                  onMouseLeave={() => setHover(null)}
                  onFocus={() => setHover(idx)}
                  onBlur={() => setHover(null)}
                  tabIndex={0}
                  aria-label={`${c.label}: ${formatNumber(c.value)}`}
                >
                  <div
                    className={cx(
                      "w-full max-w-6 rounded-t-[4px] transition-colors",
                      hover === idx ? "bg-primary" : "bg-primary/70",
                    )}
                    style={{ height: `${(c.value / top) * 100}%` }}
                  />
                </div>
              ))}
            </div>
            {h && hover !== null && (
              <div
                className="pointer-events-none absolute -top-2 z-10 -translate-x-1/2 -translate-y-full rounded-lg border border-border bg-surface px-3 py-2 text-xs whitespace-nowrap shadow-lg"
                style={{ left: `${((hover + 0.5) / columns.length) * 100}%` }}
              >
                {h.tooltip}
              </div>
            )}
          </div>
        </div>
        <div className="mt-1 ml-12 flex gap-[2px] text-[10px] text-muted">
          {columns.map((c, idx) => (
            <span key={c.key} className="flex-1 text-center tabular-nums">
              {columns.length > 8 && idx % 2 === 1 ? "" : c.label}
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
    <details className="text-xs">
      <summary className="cursor-pointer text-muted hover:text-text">Shiko si tabelë</summary>
      <div className="mt-2 max-h-64 overflow-auto rounded-lg border border-border">
        <table className="w-full text-left tabular-nums">
          <thead className="sticky top-0 bg-surface-2 text-muted">
            <tr>
              {head.map((x) => (
                <th key={x} className="px-3 py-1.5 font-medium">
                  {x}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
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
  if (total === 0) return <p className="text-sm text-muted">Pa rezultate rreziku.</p>;
  const parts = [...LEVELS].reverse();
  return (
    <div className="space-y-2">
      <div className="flex h-3 gap-[2px] overflow-hidden rounded-full">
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
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
        {parts.map((l) => (
          <li key={l.code} className="flex items-center gap-1.5">
            <span className={cx("inline-block size-2.5 rounded-sm", l.bar)} aria-hidden="true" />
            <span className="text-text">{l.label}</span>
            <span className="tabular-nums">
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
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
}) {
  return (
    <div className="rounded-xl border border-border bg-surface p-4 shadow-sm shadow-black/[0.03]">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-2 text-2xl font-semibold tabular-nums">{value}</p>
      {hint && <p className="mt-1 text-xs text-muted">{hint}</p>}
    </div>
  );
}
