import { useSyncExternalStore } from "react";

/**
 * Whether a CSS media query matches, kept in sync with the window. Without matchMedia
 * (tests, old browsers) it returns `fallback`, so tables render as on a wide screen.
 */
export function useMediaQuery(query: string, fallback = true): boolean {
  return useSyncExternalStore(
    (onChange) => {
      if (typeof window.matchMedia !== "function") return () => {};
      const m = window.matchMedia(query);
      m.addEventListener("change", onChange);
      return () => m.removeEventListener("change", onChange);
    },
    () => (typeof window.matchMedia === "function" ? window.matchMedia(query).matches : fallback),
    () => fallback,
  );
}

/** Tables from 768px up; cards below. */
export const useWide = () => useMediaQuery("(min-width: 768px)");
