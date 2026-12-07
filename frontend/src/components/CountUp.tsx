import { useEffect, useRef, useState } from "react";
import { formatNumber } from "../lib/format";
import { useMediaQuery } from "../lib/useMediaQuery";

/**
 * A number that counts up from zero when it first appears (0.5 s, ease-out); when the
 * value changes later (a filter), it counts from the old value to the new one.
 * With reduced motion, or where matchMedia is missing (tests), it shows the value at
 * once. Screen readers always get the final value, never the moving one.
 */
export function CountUp({
  value,
  decimals = 0,
  className,
}: {
  value: number;
  decimals?: number;
  className?: string;
}) {
  const reduce = useMediaQuery("(prefers-reduced-motion: reduce)", true);
  const [shown, setShown] = useState(reduce ? value : 0);
  const ref = useRef<HTMLSpanElement>(null);
  const from = useRef<number | null>(null);

  useEffect(() => {
    if (reduce) return;
    const el = ref.current;
    let raf = 0;
    const run = () => {
      const start = performance.now();
      const a = from.current ?? 0;
      from.current = value;
      const tick = (now: number) => {
        const t = Math.min(1, (now - start) / 500);
        setShown(a + (value - a) * (1 - (1 - t) ** 3));
        if (t < 1) raf = requestAnimationFrame(tick);
      };
      raf = requestAnimationFrame(tick);
    };
    if (from.current !== null) {
      run();
      return () => cancelAnimationFrame(raf);
    }
    if (!el || typeof IntersectionObserver === "undefined") {
      run();
      return () => cancelAnimationFrame(raf);
    }
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          io.disconnect();
          run();
        }
      },
      { threshold: 0.4 },
    );
    io.observe(el);
    return () => {
      io.disconnect();
      cancelAnimationFrame(raf);
    };
  }, [value, reduce]);

  const final = formatNumber(value, decimals);
  return (
    <span ref={ref} className={className}>
      <span aria-hidden="true">{reduce ? final : formatNumber(shown, decimals)}</span>
      <span className="sr-only">{final}</span>
    </span>
  );
}
