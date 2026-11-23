import { FileSearch, FlaskConical, ShieldCheck } from "lucide-react";
import type { Origin } from "../lib/api";
import { ORIGIN_DESCRIPTIONS, ORIGIN_LABELS } from "../lib/provenance";
import { cx } from "./ui/cx";

const STYLES: Record<Origin, { cls: string; Icon: typeof ShieldCheck }> = {
  real: { cls: "bg-real-bg text-real", Icon: ShieldCheck },
  derived: { cls: "bg-derived-bg text-derived", Icon: FileSearch },
  simulated: {
    cls: "bg-simulated-bg text-simulated border border-dashed border-simulated/50",
    Icon: FlaskConical,
  },
};

export function ProvenanceBadge({ origin, className }: { origin: Origin; className?: string }) {
  const { cls, Icon } = STYLES[origin];
  return (
    <span
      data-origin={origin}
      title={ORIGIN_DESCRIPTIONS[origin]}
      className={cx(
        "inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-medium",
        cls,
        className,
      )}
    >
      <Icon className="size-3" aria-hidden="true" />
      {ORIGIN_LABELS[origin]}
    </span>
  );
}
