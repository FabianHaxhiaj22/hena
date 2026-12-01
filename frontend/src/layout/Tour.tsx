import { HelpCircle } from "lucide-react";
import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Button } from "../components/ui/Button";
import { TOUR_STEPS } from "../lib/tour";
import { useMediaQuery } from "../lib/useMediaQuery";

const PAD = 8;

function findTarget(targets: string[]): HTMLElement | null {
  for (const t of targets) {
    for (const el of document.querySelectorAll<HTMLElement>(`[data-tour="${t}"]`)) {
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.height > 0) return el;
    }
  }
  return null;
}

export function HelpButton({ onClick }: { onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      data-tour="help"
      aria-label="Udhëzuesi"
      title="Udhëzuesi"
      className="inline-flex h-9 items-center gap-2 rounded-[3px] border border-mast-line px-2.5 text-sm font-medium text-mast-fg hover:bg-white/10"
    >
      <HelpCircle className="size-4" aria-hidden="true" />
      <span className="hidden xl:inline">Udhëzuesi</span>
    </button>
  );
}

export function Tour({ onClose }: { onClose: () => void }) {
  const [i, setI] = useState(0);
  const [rect, setRect] = useState<DOMRect | null>(null);
  const dialog = useRef<HTMLDivElement>(null);
  const titleId = useId();
  const phone = !useMediaQuery("(min-width: 640px)", true);
  const reduce = useMediaQuery("(prefers-reduced-motion: reduce)", true);
  const step = TOUR_STEPS[i]!;
  const last = i === TOUR_STEPS.length - 1;

  // Bring the area into view, then measure it (again on scroll and resize).
  useLayoutEffect(() => {
    const el = findTarget(step.targets);
    el?.scrollIntoView?.({ block: "center", behavior: reduce ? "auto" : "smooth" });
    let raf = 0;
    const measure = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => setRect(findTarget(step.targets)?.getBoundingClientRect() ?? null));
    };
    const settle = window.setTimeout(measure, reduce ? 0 : 420);
    measure();
    window.addEventListener("resize", measure);
    window.addEventListener("scroll", measure, true);
    return () => {
      window.clearTimeout(settle);
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", measure);
      window.removeEventListener("scroll", measure, true);
    };
  }, [step, reduce]);

  useEffect(() => {
    dialog.current?.focus();
  }, [i]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "ArrowRight" && !last) setI((x) => x + 1);
      if (e.key === "ArrowLeft") setI((x) => Math.max(0, x - 1));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, last]);

  // Popover below the area when there is room, else above; a bottom sheet on phones.
  const vw = typeof window !== "undefined" ? window.innerWidth : 1024;
  const vh = typeof window !== "undefined" ? window.innerHeight : 768;
  const width = Math.min(380, vw - 32);
  let style: React.CSSProperties = { left: "50%", top: "50%", transform: "translate(-50%, -50%)", width };
  if (phone) style = { left: 12, right: 12, bottom: 12 };
  else if (rect) {
    const left = Math.max(16, Math.min(rect.left, vw - width - 16));
    const H = 280; // about the popover's height
    if (rect.bottom + PAD + 12 + H < vh) style = { left, top: rect.bottom + PAD + 12, width };
    else if (rect.top - PAD - 12 - H > 0) style = { left, top: rect.top - PAD - 12, transform: "translateY(-100%)", width };
    // A tall area leaves no room above or below: pin the popover to a corner over it.
    else style = { right: 24, bottom: 24, width };
  }

  return createPortal(
    <div className="fixed inset-0 z-[80]">
      {rect ? (
        <div
          className="spot-enter pointer-events-none absolute rounded-[3px] outline-2 outline-offset-0 outline-white transition-all duration-300 motion-reduce:transition-none"
          style={{
            left: rect.left - PAD,
            top: rect.top - PAD,
            width: rect.width + 2 * PAD,
            height: rect.height + 2 * PAD,
            boxShadow: "0 0 0 9999px rgba(12, 12, 11, 0.66)",
          }}
          aria-hidden="true"
        />
      ) : (
        <div className="absolute inset-0 bg-[rgba(12,12,11,0.66)]" aria-hidden="true" />
      )}
      <div
        ref={dialog}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        className="absolute border-t-[6px] border-rule bg-surface p-5 text-text shadow-2xl outline-none sm:p-6"
        style={style}
      >
        <p className="text-sm font-bold text-muted">
          {i + 1} / {TOUR_STEPS.length}
        </p>
        <h2 id={titleId} className="mt-1 text-2xl font-extrabold tracking-tight">
          {step.title}
        </h2>
        <p className="mt-2 font-serif text-lg leading-snug">{step.body}</p>
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
          <button type="button" onClick={onClose} className="link text-base text-muted">
            Kalo udhëzuesin
          </button>
          <div className="flex gap-2">
            {i > 0 && (
              <Button variant="secondary" size="sm" onClick={() => setI(i - 1)}>
                Mbrapa
              </Button>
            )}
            <Button size="sm" onClick={() => (last ? onClose() : setI(i + 1))}>
              {last ? "Përfundo" : "Para"}
            </Button>
          </div>
        </div>
      </div>
    </div>,
    document.body,
  );
}
