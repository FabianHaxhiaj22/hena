import type { HTMLAttributes, ReactNode } from "react";
import { cx } from "./cx";

/** A paper panel: flat, a hairline border, square corners. */
export function Card({ className, ...rest }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cx("border border-border bg-surface", className)} {...rest} />;
}

export function CardHeader({
  title,
  description,
  action,
}: {
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border px-5 py-4">
      <div className="min-w-0">
        <h2 className="text-lg font-bold tracking-tight text-text">{title}</h2>
        {description && <p className="mt-0.5 font-serif text-base text-muted">{description}</p>}
      </div>
      {action}
    </div>
  );
}

/**
 * A newspaper section: a strong rule, a bold heading, an optional one-line serif standfirst
 * and an action on the right (usually a link).
 */
export function SectionHead({
  title,
  description,
  action,
  as: H = "h2",
  thin = false,
  id,
}: {
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  as?: "h2" | "h3";
  thin?: boolean;
  id?: string;
}) {
  return (
    <div
      className={cx(
        "mb-5 flex flex-wrap items-end justify-between gap-x-6 gap-y-2 pt-3",
        thin ? "rule-top-thin" : "rule-top",
      )}
    >
      <div className="min-w-0">
        <H
          id={id}
          className={cx(
            "font-extrabold tracking-[-0.03em] text-text",
            H === "h2" ? "text-2xl sm:text-[2.125rem] sm:leading-tight" : "text-xl",
          )}
        >
          {title}
        </H>
        {description && (
          <p className="mt-1 max-w-measure font-serif text-base text-muted sm:text-lg">{description}</p>
        )}
      </div>
      {action && <div className="shrink-0 pb-1">{action}</div>}
    </div>
  );
}

/** The heading block of a page: kicker, title, optional standfirst. */
export function PageHeader({
  kicker,
  title,
  children,
  action,
}: {
  kicker?: ReactNode;
  title: ReactNode;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-x-10 gap-y-4 pb-2">
      <div className="min-w-0 space-y-3">
        {kicker && <div className="text-sm font-semibold text-muted">{kicker}</div>}
        <h1 className="text-3xl font-extrabold tracking-[-0.035em] text-text sm:text-4xl lg:text-5xl">
          {title}
        </h1>
        {children && (
          <div className="max-w-measure font-serif text-lg text-text sm:text-xl">{children}</div>
        )}
      </div>
      {action}
    </header>
  );
}
