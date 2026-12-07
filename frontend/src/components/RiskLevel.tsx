import type { CSSProperties } from "react";
import { formatNumber, MISSING } from "../lib/format";
import { FLAG_SHORT, LEVEL_BY_CODE, type LevelCode } from "../lib/platform";
import { cx } from "./ui/cx";

const STEPS: Record<LevelCode, number> = { ulet: 1, mesem: 2, larte: 3 };

/**
 * Three bars, filled up to the level: the shape says the level even without colour.
 * `animate` (the verdict on the tender page) fills them one after another.
 */
export function LevelMeter({
  level,
  className,
  animate = false,
}: {
  level: LevelCode;
  className?: string;
  animate?: boolean;
}) {
  const n = STEPS[level];
  return (
    <span
      className={cx("inline-flex shrink-0 items-end gap-[2px]", animate && "meter-anim", className)}
      aria-hidden="true"
    >
      {[1, 2, 3].map((i) => (
        <span
          key={i}
          data-on={i <= n ? "" : undefined}
          style={animate ? ({ "--i": i - 1 } as CSSProperties) : undefined}
          className={cx(
            "inline-block w-[7px] border-[1.5px] border-current",
            i === 1 ? "h-[8px]" : i === 2 ? "h-[11px]" : "h-[14px]",
            i <= n ? "bg-current" : "opacity-60",
          )}
        />
      ))}
    </span>
  );
}

/** Risk level as words with its meter, and the 0–100 score smaller next to it. */
export function RiskLevel({
  level,
  score,
  size = "sm",
  decimals = 0,
}: {
  level: LevelCode | null;
  score: number | null;
  size?: "sm" | "lg";
  /** 1 where 89,9 and 90,1 must not both read "90" (e.g. next to the threshold). */
  decimals?: number;
}) {
  if (!level) return <span className="text-muted">{MISSING}</span>;
  const l = LEVEL_BY_CODE[level];
  if (size === "lg")
    return (
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className={cx("inline-flex items-center gap-2.5 text-3xl font-extrabold tracking-tight", l.text)}>
          <LevelMeter level={level} className="scale-125" animate />
          <span className="verdict-in">Rrezik {l.label}</span>
        </span>
        <span className="text-base text-muted">{formatNumber(score, decimals)} / 100</span>
      </div>
    );
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap">
      <span className={cx("inline-flex items-center gap-1.5 text-sm font-bold", l.text)}>
        <LevelMeter level={level} />
        {l.label}
      </span>
      <span className="text-sm text-muted">{formatNumber(score, decimals)}</span>
    </span>
  );
}

/** Fired indicators: a small red square (risk) and the short name. */
export function FlagChips({ codes, max = 3 }: { codes: string[]; max?: number }) {
  if (codes.length === 0) return <span className="text-sm text-muted">Asnjë tregues</span>;
  const shown = codes.slice(0, max);
  return (
    <span className="flex flex-wrap gap-x-3 gap-y-1">
      {shown.map((c) => (
        <span key={c} className="inline-flex items-center gap-1.5 text-sm whitespace-nowrap text-text">
          <span className="inline-block size-[7px] bg-risk" aria-hidden="true" />
          {FLAG_SHORT[c] ?? c}
        </span>
      ))}
      {codes.length > max && (
        <span
          className="text-sm text-muted"
          title={codes.slice(max).map((c) => FLAG_SHORT[c] ?? c).join(", ")}
        >
          +{codes.length - max}
        </span>
      )}
    </span>
  );
}
