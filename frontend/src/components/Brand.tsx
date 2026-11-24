import { Link } from "react-router";

export const DISCLAIMER = "Rezultati tregon sinjale rreziku, jo provë korrupsioni.";
export const SYNTHETIC_NOTICE =
  "Të dhëna sintetike, të modeluara sipas statistikave reale të prokurimeve.";

export function Logo({ className = "size-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <rect width="32" height="32" rx="8" className="fill-[#13315c] dark:fill-[#1a2f55]" />
      <path d="M20.5 7.5a9 9 0 1 0 4 13.6A7.5 7.5 0 0 1 20.5 7.5z" fill="#f2e8cf" />
    </svg>
  );
}

export function Wordmark() {
  return (
    <div className="flex items-center gap-2.5">
      <Logo />
      <div className="leading-tight">
        <p className="text-[15px] font-semibold tracking-tight text-text">Hëna</p>
        <p className="text-[11px] text-muted">Tregues rreziku · Shëndetësia</p>
      </div>
    </div>
  );
}

export function Disclaimer({ className = "" }: { className?: string }) {
  return <p className={`text-xs text-muted ${className}`}>{DISCLAIMER}</p>;
}

/** The single data notice of the app: one quiet line in the footer. */
export function FooterNotice() {
  return (
    <p className="text-xs text-muted">
      <Link to="/metodologjia" className="underline-offset-2 hover:text-text hover:underline">
        {SYNTHETIC_NOTICE}
      </Link>
      <span aria-hidden="true"> · </span>
      {DISCLAIMER}
    </p>
  );
}
