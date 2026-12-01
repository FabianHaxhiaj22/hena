import type { ReactNode } from "react";
import { Link } from "react-router";
import { MISSING } from "../lib/format";

export function Dl({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2">
      {items.map(([k, v]) => (
        <div key={k}>
          <dt className="text-xs text-muted">{k}</dt>
          <dd className="text-sm font-medium">{v ?? MISSING}</dd>
        </div>
      ))}
    </dl>
  );
}

export function EntityLink({
  to,
  children,
}: {
  to: string;
  children: ReactNode;
}) {
  return (
    <Link to={to} className="text-primary underline-offset-2 hover:underline">
      {children}
    </Link>
  );
}
