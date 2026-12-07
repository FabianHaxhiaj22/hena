/**
 * Motion helpers. The look lives in index.css ("Motion"); these hooks only add and
 * remove classes, and do nothing with prefers-reduced-motion or where the browser
 * APIs are missing (tests), so content is always there without them.
 */
import { useEffect, useLayoutEffect, useRef, type RefObject } from "react";

export const EASE_OUT = "cubic-bezier(0.2, 0.7, 0.2, 1)";

export function reducedMotion(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return true;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/** The outermost sections (or data-rise blocks) of a page: nested ones move with them. */
function candidates(root: HTMLElement): HTMLElement[] {
  const out: HTMLElement[] = [];
  root.querySelectorAll<HTMLElement>("section, [data-rise]").forEach((el) => {
    const outer = el.parentElement?.closest("section, [data-rise]");
    if (!outer || !root.contains(outer)) out.push(el);
  });
  return out;
}

/**
 * Sections that start below the fold wait (faded, a little lower) and rise in as they
 * enter the viewport; chart marks inside them wait too, so bars grow when seen. What is
 * already on screen is never hidden. New sections (data arriving later) are picked up.
 */
export function useScrollReveal(root: RefObject<HTMLElement | null>, key: string) {
  useEffect(() => {
    const el = root.current;
    if (!el || reducedMotion()) return;
    if (typeof IntersectionObserver === "undefined" || typeof MutationObserver === "undefined") return;
    const seen = new WeakSet<Element>();
    const show = (t: HTMLElement) => {
      t.classList.add("rv-go");
      t.classList.remove("rv-wait");
      t.addEventListener("transitionend", () => t.classList.remove("rv-go"), { once: true });
    };
    const io = new IntersectionObserver(
      (entries) => {
        for (const e of entries) {
          if (!e.isIntersecting) continue;
          io.unobserve(e.target);
          show(e.target as HTMLElement);
        }
      },
      { rootMargin: "0px 0px -6% 0px", threshold: 0.04 },
    );
    const scan = () => {
      const fold = window.innerHeight * 0.94;
      for (const s of candidates(el)) {
        if (seen.has(s)) continue;
        seen.add(s);
        if (s.getBoundingClientRect().top < fold) continue;
        s.classList.add("rv-wait");
        io.observe(s);
      }
    };
    scan();
    let raf = 0;
    const mo = new MutationObserver(() => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(scan);
    });
    mo.observe(el, { childList: true, subtree: true });
    return () => {
      cancelAnimationFrame(raf);
      mo.disconnect();
      io.disconnect();
    };
  }, [root, key]);
}

/**
 * Rows that change place slide to it instead of jumping (FLIP). Mark each child with
 * data-flip="<stable key>"; pass what changes the order as `dep`.
 */
export function useFlip<T extends HTMLElement>(dep: unknown) {
  const ref = useRef<T>(null);
  const last = useRef(new Map<string, number>());
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const now = new Map<string, number>();
    const animate = !reducedMotion();
    for (const child of Array.from(el.children) as HTMLElement[]) {
      const key = child.dataset.flip;
      if (!key) continue;
      const top = child.offsetTop;
      now.set(key, top);
      const was = last.current.get(key);
      if (animate && was !== undefined && Math.abs(was - top) > 1 && typeof child.animate === "function") {
        child.animate([{ transform: `translateY(${was - top}px)` }, { transform: "none" }], {
          duration: 350,
          easing: EASE_OUT,
        });
      }
    }
    last.current = now;
  }, [dep]);
  return ref;
}

/**
 * True only while the app is first loading (the first two seconds after the page was
 * opened), so a flourish such as the logo's phase plays once, not on every page.
 */
export function justLoaded(): boolean {
  return typeof performance !== "undefined" && performance.now() < 2000;
}
