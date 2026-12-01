import { formatNumber } from "./format";
import type { YearRow } from "./platform";

/** Round axis ticks from 0 to just above max (about four steps of 1, 2, 2.5 or 5 × 10^n). */
export function niceTicks(max: number): number[] {
  if (max <= 0) return [0];
  const raw = max / 4;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? raw;
  const out: number[] = [];
  for (let t = 0; t <= max + step * 0.999; t += step) out.push(Math.round(t * 100) / 100);
  return out;
}

export function formatCompact(v: number): string {
  if (v >= 1e9) return `${formatNumber(v / 1e9, v % 1e9 ? 1 : 0)} mld`;
  if (v >= 1e6) return `${formatNumber(v / 1e6, v % 1e6 ? 1 : 0)} mln`;
  if (v >= 1e4) return `${formatNumber(v / 1e3, 0)} mijë`;
  return formatNumber(v);
}

/** Every year from the first to the last, with zeros for years without tenders. */
export function fillYears(rows: YearRow[]): YearRow[] {
  if (rows.length === 0) return rows;
  const by = new Map(rows.map((r) => [r.year, r]));
  const first = rows[0]!.year;
  const last = rows[rows.length - 1]!.year;
  const out: YearRow[] = [];
  for (let y = first; y <= last; y++)
    out.push(
      by.get(y) ?? { year: y, tenders: 0, value: 0, avg_score: null, single_bid_share: null, high: 0 },
    );
  return out;
}
