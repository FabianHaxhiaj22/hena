import { LEVEL_BY_CODE, FLAG_SHORT, type LevelCode } from "../lib/platform";
import { formatNumber, MISSING } from "../lib/format";
import { cx } from "./ui/cx";

/** Risk level as words, with the 0–100 score smaller next to it. */
export function RiskLevel({
  level,
  score,
  size = "sm",
}: {
  level: LevelCode | null;
  score: number | null;
  size?: "sm" | "lg";
}) {
  if (!level) return <span className="text-muted">{MISSING}</span>;
  const l = LEVEL_BY_CODE[level];
  if (size === "lg")
    return (
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className={cx("rounded-lg px-3 py-1 text-xl font-semibold", l.badge)}>
          Rrezik {l.label}
        </span>
        <span className="text-sm text-muted tabular-nums">
          {formatNumber(score, 0)} / 100
        </span>
      </div>
    );
  return (
    <span className="inline-flex items-baseline gap-1.5 whitespace-nowrap">
      <span className={cx("rounded-full px-2 py-0.5 text-xs font-semibold", l.badge)}>
        {l.label}
      </span>
      <span className="text-[11px] text-muted tabular-nums">{formatNumber(score, 0)}</span>
    </span>
  );
}

export function FlagChips({ codes, max = 3 }: { codes: string[]; max?: number }) {
  if (codes.length === 0) return <span className="text-xs text-muted">Asnjë</span>;
  const shown = codes.slice(0, max);
  return (
    <span className="flex flex-wrap gap-1">
      {shown.map((c) => (
        <span
          key={c}
          className="rounded-md bg-surface-2 px-1.5 py-0.5 text-[11px] whitespace-nowrap text-text"
        >
          {FLAG_SHORT[c] ?? c}
        </span>
      ))}
      {codes.length > max && (
        <span
          className="px-1 text-[11px] text-muted"
          title={codes.slice(max).map((c) => FLAG_SHORT[c] ?? c).join(", ")}
        >
          +{codes.length - max}
        </span>
      )}
    </span>
  );
}
