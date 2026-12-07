import {
  changedFrom,
  formatThreshold,
  moveText,
  requestBody,
  resetOne,
  sameSettings,
  slopeY,
  type RankRow,
  type Settings,
} from "./whatif";

const v2: Settings = {
  weights: { single_bidder: 0.3, bid_rotation: 0.4 },
  thresholds: { single_bidder: 1, bid_rotation: 0.25 },
  anomaly_weight: 0.1,
};

const row = (o: Partial<RankRow>): RankRow => ({
  id: 1,
  key: "SIN-T-1",
  title: "T",
  subsector: null,
  score_v2: 90,
  score: 95,
  rank_v2: 10,
  rank: 10,
  move: 0,
  status: "same",
  ...o,
});

describe("what-if settings", () => {
  it("compares settings and ignores slider float noise", () => {
    expect(sameSettings(v2, structuredClone(v2))).toBe(true);
    const noisy = { ...v2, anomaly_weight: 0.1 + 1e-12 };
    expect(sameSettings(v2, noisy)).toBe(true);
    expect(sameSettings(v2, { ...v2, anomaly_weight: 0 })).toBe(false);
  });

  it("lists what changed and puts one indicator back to v2", () => {
    const s: Settings = {
      weights: { single_bidder: 0.5, bid_rotation: 0.4 },
      thresholds: { single_bidder: 1, bid_rotation: 0.1 },
      anomaly_weight: 0,
    };
    expect(changedFrom(s, v2).sort()).toEqual(["anomaly", "bid_rotation", "single_bidder"]);
    const back = resetOne(s, v2, "bid_rotation");
    expect(changedFrom(back, v2).sort()).toEqual(["anomaly", "single_bidder"]);
    expect(changedFrom(resetOne(back, v2, "anomaly"), v2)).toEqual(["single_bidder"]);
  });

  it("rounds the request body", () => {
    const s = { ...v2, thresholds: { ...v2.thresholds, bid_rotation: 0.1 + 0.2 } };
    expect(requestBody(s).thresholds.bid_rotation).toBe(0.3);
  });
});

describe("what-if formatting", () => {
  it("formats thresholds by unit", () => {
    expect(formatThreshold(0.98, "percent")).toBe("98%");
    expect(formatThreshold(0.985, "percent")).toBe("98,5%");
    expect(formatThreshold(3, "count")).toBe("3");
    expect(formatThreshold(0.25, "p")).toBe("0,25");
  });

  it("says how a tender moved", () => {
    expect(moveText(row({ status: "entered", rank_v2: 312, rank: 4 }), 50)).toBe("hyri nga #312");
    expect(moveText(row({ status: "left", rank_v2: 3, rank: 75 }), 50)).toBe("doli në #75");
    expect(moveText(row({ status: "up", move: 12 }), 50)).toBe("▲ 12");
    expect(moveText(row({ status: "down", move: -3 }), 50)).toBe("▼ 3");
    expect(moveText(row({}), 50)).toBe("pa ndryshim");
  });

  it("puts every rank past the top N on one row below #N", () => {
    const H = 380;
    expect(slopeY(1, 50, H)).toBe(10);
    expect(slopeY(51, 50, H)).toBe(slopeY(999, 50, H));
    expect(slopeY(51, 50, H)).toBeGreaterThan(slopeY(50, 50, H));
    expect(slopeY(999, 50, H)).toBe(H - 10);
  });
});
