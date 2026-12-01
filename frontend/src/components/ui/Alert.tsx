import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "./cx";

type Tone = "info" | "success" | "warning" | "danger";

/** Errors are ink with a heavy rule (red means risk in Hëna, not "something broke"). */
const TONES: Record<Tone, { cls: string; Icon: typeof Info }> = {
  info: { cls: "border-info bg-info-bg text-info", Icon: Info },
  success: { cls: "border-success bg-success-bg text-success", Icon: CheckCircle2 },
  warning: { cls: "border-risk-mid bg-risk-mid-bg text-risk-mid", Icon: AlertTriangle },
  danger: { cls: "border-rule bg-surface-2 text-text", Icon: XCircle },
};

export function Alert({
  tone = "info",
  title,
  children,
  className,
}: {
  tone?: Tone;
  title?: ReactNode;
  children?: ReactNode;
  className?: string;
}) {
  const { cls, Icon } = TONES[tone];
  return (
    <div
      role={tone === "danger" ? "alert" : "status"}
      className={cx("flex gap-3 border-l-4 px-4 py-3 text-base", cls, className)}
    >
      <Icon className="mt-1 size-4 shrink-0" aria-hidden="true" />
      <div className="min-w-0 space-y-1">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className="text-text">{children}</div>}
      </div>
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  children,
}: {
  icon?: ReactNode;
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-6 py-12 text-center">
      {icon && <div className="text-muted">{icon}</div>}
      <p className="text-lg font-bold text-text">{title}</p>
      {children && <div className="max-w-md font-serif text-base text-muted">{children}</div>}
    </div>
  );
}
