import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { GLOSSARY } from "../lib/glossary";

/**
 * A technical term with its plain meaning on hover, focus or tap. The tooltip is placed
 * in the viewport (never off-screen on a phone) and announced with aria-describedby.
 */
export function Term({
  t,
  text: given,
  children,
  label,
  plain = false,
}: {
  t: string;
  text?: ReactNode;
  children?: ReactNode;
  /** Accessible name when the trigger is an icon. */
  label?: string;
  /** No dotted underline (for an icon trigger such as InfoTip). */
  plain?: boolean;
}) {
  const text = given ?? GLOSSARY[t] ?? t;
  const id = useId();
  const ref = useRef<HTMLButtonElement>(null);
  const [pos, setPos] = useState<{ left: number; top: number; below: boolean } | null>(null);

  const show = useCallback(() => {
    const r = ref.current?.getBoundingClientRect();
    if (!r) return;
    const width = Math.min(288, window.innerWidth - 24);
    const left = Math.max(12, Math.min(r.left + r.width / 2 - width / 2, window.innerWidth - width - 12));
    const below = r.top < 120;
    setPos({ left, top: below ? r.bottom + 8 : r.top - 8, below });
  }, []);
  const hide = useCallback(() => setPos(null), []);

  useEffect(() => {
    if (!pos) return;
    const close = (e: Event) => {
      if (e.type === "keydown" && (e as KeyboardEvent).key !== "Escape") return;
      hide();
    };
    window.addEventListener("scroll", hide, true);
    window.addEventListener("keydown", close);
    return () => {
      window.removeEventListener("scroll", hide, true);
      window.removeEventListener("keydown", close);
    };
  }, [pos, hide]);

  return (
    <>
      <button
        ref={ref}
        type="button"
        className={
          plain
            ? "inline-flex cursor-help items-center align-[-0.15em] text-muted hover:text-text"
            : "cursor-help border-b border-dotted border-current font-[inherit] text-[inherit] leading-[inherit] tracking-[inherit] [text-transform:inherit]"
        }
        aria-label={label}
        aria-describedby={pos ? id : undefined}
        onMouseEnter={show}
        onMouseLeave={hide}
        onFocus={show}
        onBlur={hide}
        onClick={() => (pos ? hide() : show())}
      >
        {children ?? t}
      </button>
      {pos &&
        createPortal(
          <span
            id={id}
            role="tooltip"
            className="pointer-events-none fixed z-[60] w-72 max-w-[calc(100vw-24px)] border border-rule bg-surface px-3 py-2 font-sans text-sm leading-snug font-normal text-text normal-case shadow-lg"
            style={{
              left: pos.left,
              top: pos.top,
              transform: pos.below ? undefined : "translateY(-100%)",
            }}
          >
            {text}
          </span>,
          document.body,
        )}
    </>
  );
}
