import { Link } from "react-router";

export const DISCLAIMER = "Rezultati tregon sinjale rreziku, jo provë korrupsioni.";
export const SYNTHETIC_NOTICE =
  "Të dhëna sintetike, të modeluara sipas statistikave reale të prokurimeve.";

/** The mark: a half-lit moon in the current text colour. */
export function Logo({ className = "size-7" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <circle cx="16" cy="16" r="14" fill="none" stroke="currentColor" strokeWidth="2" />
      <path d="M16 2a14 14 0 0 1 0 28a7.5 14 0 0 0 0-28z" fill="currentColor" />
    </svg>
  );
}

export function Wordmark({ className = "" }: { className?: string }) {
  return (
    <span className={`flex items-center gap-2.5 ${className}`}>
      <Logo />
      <span className="text-[1.5rem] leading-none font-extrabold tracking-[-0.035em]">Hëna</span>
    </span>
  );
}

export function Disclaimer({ className = "" }: { className?: string }) {
  return <p className={`text-sm text-muted ${className}`}>{DISCLAIMER}</p>;
}

/** The single data notice of the app: one quiet line in the footer. */
export function FooterNotice() {
  return (
    <p className="text-sm text-muted">
      <Link to="/metodologjia" className="link hover:text-text">
        {SYNTHETIC_NOTICE}
      </Link>
      <span aria-hidden="true"> · </span>
      {DISCLAIMER}
    </p>
  );
}
