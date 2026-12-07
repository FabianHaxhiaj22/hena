import { describe, expect, it } from "vitest";
import { combined, ruleScore, ruleScoreV3 } from "./method";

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

describe("v3 arithmetic of the methodology example", () => {
  it("reproduces the stored indicator part of SIN-T-004362 (0,9180)", () => {
    // single bidder, split purchase, upheld appeal at the buyer, repeat winner (0,9179),
    // buyer concentration (0,5652): three tender-level families, so two count double.
    const fired = [
      { code: "single_bidder", weight: 0.3, strength: 1 },
      { code: "split_purchase", weight: 0.35, strength: 1 },
      { code: "upheld_appeal_institution", weight: 0.2, strength: 1 },
      { code: "repeat_winner", weight: 0.5, strength: 0.9179 },
      { code: "buyer_concentration", weight: 0.15, strength: 0.5652 },
    ];
    const { rule, families } = ruleScoreV3(fired);
    expect(rule).toBeCloseTo(0.918, 3);
    expect(families.find((f) => f.family === "supplier")!.multiplier).toBe(1);
    expect(families.find((f) => f.family === "splitting")!.multiplier).toBe(2);
    expect(families.find((f) => f.family === "context")!.multiplier).toBe(1);
  });

  it("equals v2's noisy-OR when all evidence is in one family", () => {
    const one = [
      { code: "single_bidder", weight: 0.3, strength: 1 },
      { code: "high_bid_ratio", weight: 0.25, strength: 1 },
    ];
    expect(ruleScoreV3(one).rule).toBeCloseTo(ruleScore(one), 10);
    expect(ruleScoreV3([]).rule).toBe(0);
  });
});
