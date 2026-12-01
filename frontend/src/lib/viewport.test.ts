import { describe, expect, it } from "vitest";
import { fitBox, MAX_W, MIN_W, panBy, zoomAt } from "./viewport";

describe("viewport", () => {
  const b = { x: 0, y: 0, w: 1000, h: 1000 };

  it("zooms in around a point and keeps that point in place", () => {
    const z = zoomAt(b, 2, 250, 750);
    expect(z).toEqual({ x: 125, y: 375, w: 500, h: 500 });
    // The point's position relative to the box is the same before and after.
    expect((250 - z.x) / z.w).toBeCloseTo((250 - b.x) / b.w);
    expect((750 - z.y) / z.h).toBeCloseTo((750 - b.y) / b.h);
  });

  it("zooms out and limits the zoom both ways", () => {
    expect(zoomAt(b, 0.5, 500, 500).w).toBe(MAX_W);
    expect(zoomAt(b, 1000, 500, 500).w).toBe(MIN_W);
  });

  it("pans by a distance", () => {
    expect(panBy(b, 30, -10)).toEqual({ x: -30, y: 10, w: 1000, h: 1000 });
  });

  it("fits a padded box around points, with a minimum size", () => {
    expect(fitBox([])).toBeNull();
    expect(fitBox([{ x: 100, y: 100 }, { x: 500, y: 300 }], 40, 160)).toEqual({
      x: 60,
      y: 60,
      w: 480,
      h: 280,
    });
    const one = fitBox([{ x: 200, y: 200 }], 20, 100)!;
    expect(one.w).toBe(140);
    expect(one.x + one.w / 2).toBe(200);
  });
});
