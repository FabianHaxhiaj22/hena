import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";
import type { ReactNode } from "react";
import { Term } from "../Term";
import { cx } from "./cx";

type Tone = "info" | "success" | "warning" | "danger";

/**
 * Errors are ink with a heavy rule (red means risk in Hëna, not "something broke"). Info is
 * the quiet one: a thin rule and small muted text, since it is context, not a warning.
 */
const TONES: Record<Tone, { cls: string; Icon: typeof Info }> = {
  info: { cls: "border-l-2 border-border px-3 py-2 text-sm text-muted", Icon: Info },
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
      className={cx(
        "flex",
        tone === "info" ? "gap-2" : "gap-3 border-l-4 px-4 py-3 text-base",
        cls,
        className,
      )}
    >
      <Icon className={cx("shrink-0", tone === "info" ? "mt-0.5 size-3.5" : "mt-1 size-4")} aria-hidden="true" />
      <div className="min-w-0 space-y-1">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={tone === "info" ? undefined : "text-text"}>{children}</div>}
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

/** A small "i": the details of a note or a label, on hover, focus or tap. */
export function InfoTip({ text, label = "Më shumë" }: { text: ReactNode; label?: string }) {
  return (
    <Term t={label} text={text} label={label} plain>
      <Info className="size-4" aria-hidden="true" />
    </Term>
  );
}

/**
 * A quiet one-line note, for context that is worth knowing but is not a warning. Details
 * go in the optional tooltip, so the page stays calm.
 */
export function Note({ children, tip, className }: { children: ReactNode; tip?: ReactNode; className?: string }) {
  return (
    <p role="note" className={cx("flex items-start gap-1.5 text-sm text-muted", className)}>
      <span className="min-w-0">
        {children}
        {tip && (
          <>
            {" "}
            <InfoTip text={tip} />
          </>
        )}
      </span>
    </p>
  );
}
