import { cx } from "./cx";

/**
 * A small "working" mark for buttons and inline waits: three squares that breathe one
 * after another (no spinning). Static with reduced motion.
 */
export function Spinner({ className }: { className?: string }) {
  return (
    <span className={cx("inline-flex items-center gap-[3px]", className ?? "size-5")} aria-hidden="true">
      {[0, 1, 2].map((i) => (
        <span
          key={i}
          className="busy-dot inline-block size-[5px] bg-current"
          style={{ animationDelay: `${i * 160}ms` }}
        />
      ))}
    </span>
  );
}

/** A grey block in place of content that is loading (soft shimmer). */
export function Skeleton({ className }: { className?: string }) {
  return <div className={cx("skeleton", className)} aria-hidden="true" />;
}

/** A few lines of text that are loading. The label is read by screen readers only. */
export function SkeletonLines({
  lines = 3,
  label = "Duke u ngarkuar…",
  className,
}: {
  lines?: number;
  label?: string;
  className?: string;
}) {
  return (
    <div role="status" className={cx("space-y-2.5", className)}>
      <span className="sr-only">{label}</span>
      {Array.from({ length: lines }, (_, i) => (
        <Skeleton key={i} className={cx("h-4", i === lines - 1 ? "w-2/3" : "w-full")} />
      ))}
    </div>
  );
}

/** A page that is loading: the shape of a heading, a row of figures and a list. */
export function PageLoader({ label = "Duke u ngarkuar…" }: { label?: string }) {
  return (
    <div role="status" className="min-h-[40vh] space-y-8 py-2">
      <span className="sr-only">{label}</span>
      <div className="space-y-3">
        <Skeleton className="h-4 w-40" />
        <Skeleton className="h-10 w-2/3 max-w-xl" />
      </div>
      <div className="grid grid-cols-2 gap-6 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="space-y-2 border-t-2 border-border pt-3">
            <Skeleton className="h-3.5 w-1/2" />
            <Skeleton className="h-7 w-2/3" />
          </div>
        ))}
      </div>
      <div className="space-y-4 border-t border-border pt-4">
        {[0, 1, 2, 3, 4].map((i) => (
          <div key={i} className="flex items-center gap-4">
            <Skeleton className="h-4 w-20 shrink-0" />
            <Skeleton className="h-4 flex-1" />
            <Skeleton className="hidden h-4 w-32 shrink-0 sm:block" />
          </div>
        ))}
      </div>
    </div>
  );
}
