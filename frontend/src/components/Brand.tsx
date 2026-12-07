import { useState } from "react";
import { Link } from "react-router";
import { justLoaded, reducedMotion } from "../lib/motion";

export const DISCLAIMER = "Rezultati tregon sinjale rreziku, jo provë korrupsioni.";
export const SYNTHETIC_NOTICE =
  "Të dhëna sintetike, të modeluara sipas statistikave reale të prokurimeve.";

/** The lit part of the moon, as wide as `rx` leaves it (14 = new moon, 7.5 = the mark). */
const LIT = (rx: number) => `M16 2a14 14 0 0 1 0 28a${rx} 14 0 0 0 0-28z`;

/**
 * The mark: a half-lit moon in the current text colour. On the first load of the app
 * (once, and never with reduced motion) the light grows from a thin crescent to the
 * mark's phase in half a second.
 */
export function Logo({ className = "size-7" }: { className?: string }) {
  const [phase] = useState(() => !reducedMotion() && justLoaded());
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <circle cx="16" cy="16" r="14" fill="none" stroke="currentColor" strokeWidth="2" />
      <path d={phase ? LIT(13) : LIT(7.5)} fill="currentColor">
        {phase && (
          <animate
            attributeName="d"
            values={`${LIT(13)};${LIT(7.5)}`}
            dur="500ms"
            begin="150ms"
            calcMode="spline"
            keySplines="0.2 0.7 0.2 1"
            fill="freeze"
          />
        )}
      </path>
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
