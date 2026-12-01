import { describe, expect, it } from "vitest";
import { combined, ruleScore } from "./method";

describe("score arithmetic of the methodology example", () => {
  it("reproduces the stored indicator part of SIN-T-000756 (0,7324)", () => {
    // single bidder, bid near ceiling, short deadline, upheld appeal, rotation (strength 0,5086)
    const fired = [
      { weight: 0.3, strength: 1 },
      { weight: 0.25, strength: 1 },
      { weight: 0.2, strength: 1 },
      { weight: 0.2, strength: 1 },
      { weight: 0.4, strength: 0.5086 },
    ];
    expect(ruleScore(fired)).toBeCloseTo(0.7324, 4);
    expect(combined(ruleScore(fired), 0.8639)).toBeCloseTo(0.9 * 0.7324 + 0.08639, 3);
  });

  it("gives 0 without indicators and never more than 1", () => {
    expect(ruleScore([])).toBe(0);
    expect(ruleScore([{ weight: 1, strength: 1 }, { weight: 0.5, strength: 1 }])).toBe(1);
  });
});
