/**
 * Albanian display formats.
 *   formatLek(57979621)      -> "57 979 621 lekë"
 *   formatDate("2024-03-15") -> "15.03.2024"
 * Thousands are separated with a no-break space so values never wrap mid-number.
 */

const NBSP = String.fromCharCode(0xa0); // no-break space
export const MISSING = "—";

export function formatNumber(value: number | null | undefined, decimals = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return MISSING;
  const negative = value < 0;
  const fixed = Math.abs(value).toFixed(decimals);
  const [intPart = "0", frac] = fixed.split(".");
  const grouped = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, NBSP);
  return (negative ? "-" : "") + grouped + (frac ? "," + frac : "");
}

export function formatLek(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return MISSING;
  return `${formatNumber(Math.round(value))}${NBSP}lekë`;
}

export function formatPercent(value: number | null | undefined, decimals = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return MISSING;
  return `${formatNumber(value * 100, decimals)}%`;
}

function toDate(value: string | Date | null | undefined): Date | null {
  if (!value) return null;
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : value;
  // Plain dates ("2024-03-15") are calendar dates: don't shift them through UTC.
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  const d = m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])) : new Date(value);
  return Number.isNaN(d.getTime()) ? null : d;
}

const pad = (n: number) => String(n).padStart(2, "0");

export function formatDate(value: string | Date | null | undefined): string {
  const d = toDate(value);
  if (!d) return MISSING;
  return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()}`;
}

export function formatDateTime(value: string | Date | null | undefined): string {
  const d = toDate(value);
  if (!d) return MISSING;
  return `${formatDate(d)}, ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
