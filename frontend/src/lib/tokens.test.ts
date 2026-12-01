/**
 * WCAG AA contrast of the design tokens, read from index.css, in light and dark mode.
 * Text pairs need 4.5:1; chart marks and control borders that carry meaning need 3:1.
 */
/// <reference types="node" />
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

// Resolved from the test file itself (vitest runs from the frontend folder).
const css = readFileSync(resolve(dirname(fileURLToPath(import.meta.url)), "../index.css"), "utf8");

function block(selector: string): Record<string, string> {
  const start = css.indexOf(`${selector} {`);
  const body = css.slice(start, css.indexOf("}", start));
  return Object.fromEntries([...body.matchAll(/--c-([\w-]+):\s*(#[0-9a-f]{6})/gi)].map((m) => [m[1]!, m[2]!]));
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
}

function contrast(a: string, b: string): number {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p);
  return (x! + 0.05) / (y! + 0.05);
}

const TEXT: [string, string][] = [
  ["text", "bg"],
  ["text", "surface"],
  ["text", "surface-2"],
  ["muted", "bg"],
  ["muted", "surface"],
  ["muted", "surface-2"],
  ["primary-fg", "primary"],
  ["risk", "bg"],
  ["risk", "surface"],
  ["risk", "risk-bg"],
  ["risk-mid", "bg"],
  ["risk-mid", "surface"],
  ["risk-mid", "risk-mid-bg"],
  ["risk-low", "bg"],
  ["risk-low", "surface"],
  ["risk-low", "risk-low-bg"],
  ["success", "success-bg"],
  ["info", "info-bg"],
  ["text", "risk-bg"],
  ["text", "info-bg"],
  ["mast-fg", "mast"],
  ["mast-muted", "mast"],
];

const GRAPHIC: [string, string][] = [
  ["chart", "track"],
  ["chart", "surface"],
  ["risk", "track"],
  ["risk", "surface"],
  ["chart-soft", "surface"],
  ["chart-soft", "bg"],
  ["risk-mid", "track"],
];

describe.each([
  ["light", ":root"],
  ["dark", ".dark"],
])("contrast in %s mode", (_, selector) => {
  const t = block(selector);
  it.each(TEXT)("text %s on %s is at least 4.5:1", (fg, bg) => {
    expect(t[fg], fg).toBeDefined();
    expect(t[bg], bg).toBeDefined();
    expect(contrast(t[fg]!, t[bg]!)).toBeGreaterThanOrEqual(4.5);
  });
  it.each(GRAPHIC)("graphic %s on %s is at least 3:1", (fg, bg) => {
    expect(contrast(t[fg]!, t[bg]!)).toBeGreaterThanOrEqual(3);
  });
});
