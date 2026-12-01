import type { ReactNode } from "react";
import { Link } from "react-router";
import { MISSING } from "../lib/format";

export function Dl({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2">
      {items.map(([k, v]) => (
        <div key={k}>
          <dt className="text-sm text-muted">{k}</dt>
          <dd className="text-base font-semibold">{v ?? MISSING}</dd>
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
    <Link to={to} className="link">
      {children}
    </Link>
  );
}
