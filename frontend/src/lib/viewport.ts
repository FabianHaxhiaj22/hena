/**
 * Zoom and pan of an SVG as a viewBox. Pure functions, so the maths is tested apart from
 * the pointer handling in NetworkGraph.
 */

export interface Box {
  x: number;
  y: number;
  w: number;
  h: number;
}

export const MIN_W = 40; // most zoomed in: 40 of 1000 units across
export const MAX_W = 1600; // most zoomed out

/** Zoom by `factor` (> 1 zooms in) keeping the point (px, py) where it is on screen. */
export function zoomAt(b: Box, factor: number, px: number, py: number): Box {
  const w = Math.min(MAX_W, Math.max(MIN_W, b.w / factor));
  const f = b.w / w;
  const h = b.h / f;
  return { x: px - (px - b.x) / f, y: py - (py - b.y) / f, w, h };
}

/** Move the view by (dx, dy) in SVG units (dragging right moves the content right). */
export function panBy(b: Box, dx: number, dy: number): Box {
  return { ...b, x: b.x - dx, y: b.y - dy };
}

/** The smallest box around the points, padded, at least `min` wide and high. */
export function fitBox(points: { x: number; y: number }[], pad = 40, min = 160): Box | null {
  if (points.length === 0) return null;
  let x0 = Infinity;
  let y0 = Infinity;
  let x1 = -Infinity;
  let y1 = -Infinity;
  for (const p of points) {
    x0 = Math.min(x0, p.x);
    y0 = Math.min(y0, p.y);
    x1 = Math.max(x1, p.x);
    y1 = Math.max(y1, p.y);
  }
  const w = Math.max(x1 - x0, min) + 2 * pad;
  const h = Math.max(y1 - y0, min) + 2 * pad;
  const cx = (x0 + x1) / 2;
  const cy = (y0 + y1) / 2;
  return { x: cx - w / 2, y: cy - h / 2, w, h };
}

export const boxToViewBox = (b: Box) => `${b.x} ${b.y} ${b.w} ${b.h}`;
