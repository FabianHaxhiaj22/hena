import {
  changedFrom,
  formatBalance,
  formatCorroboration,
  formatThreshold,
  frozenSettings,
  metaPath,
  moveText,
  requestBody,
  resetOne,
  sameSettings,
  slopeY,
  whatIfModelOf,
  type RankRow,
  type Settings,
  type WhatIfMeta,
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
  score_frozen: 90,
  score: 95,
  rank_frozen: 10,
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

  it("rounds the request body and names the model", () => {
    const s = { ...v2, thresholds: { ...v2.thresholds, bid_rotation: 0.1 + 0.2 } };
    expect(requestBody(s, "v2").thresholds.bid_rotation).toBe(0.3);
    expect(requestBody(s, "v2").model).toBe("v2");
    expect(requestBody(s).model).toBe("v3");
  });
});

const v3: Settings = { ...v2, thresholds: { ...v2.thresholds, bid_rotation: 0.01 }, corroboration: 1, overall_weight: 0.5 };

describe("what-if on v3", () => {
  it("is the default model, v2 only on request", () => {
    expect(whatIfModelOf(new URLSearchParams(""))).toBe("v3");
    expect(whatIfModelOf(new URLSearchParams("model=v2"))).toBe("v2");
    expect(whatIfModelOf(new URLSearchParams("model=v9"))).toBe("v3");
    expect(metaPath("v3")).toBe("/api/whatif/meta");
    expect(metaPath("v2")).toBe("/api/whatif/meta?model=v2");
  });

  it("tracks corroboration and the rank balance as knobs of their own", () => {
    expect(sameSettings(v3, structuredClone(v3))).toBe(true);
    const s = { ...v3, corroboration: 0, overall_weight: 0 };
    expect(changedFrom(s, v3).sort()).toEqual(["corroboration", "overall"]);
    expect(changedFrom(resetOne(s, v3, "overall"), v3)).toEqual(["corroboration"]);
    expect(sameSettings(resetOne(resetOne(s, v3, "overall"), v3, "corroboration"), v3)).toBe(true);
  });

  it("sends corroboration and the balance for v3 only", () => {
    const body = requestBody({ ...v3, overall_weight: 0.25 + 1e-12 }, "v3");
    expect(body.corroboration).toBe(1);
    expect(body.overall_weight).toBe(0.25);
    const old = requestBody(v3, "v2");
    expect("corroboration" in old || "overall_weight" in old).toBe(false);
  });

  it("reads the frozen settings from the model's own preset", () => {
    const meta = {
      model: "v3",
      presets: [
        { code: "v3", label: "", description: "", ...v3 },
        { code: "within_subsector", label: "", description: "", ...v3, overall_weight: 0 },
      ],
    } as unknown as WhatIfMeta;
    expect(frozenSettings(meta)).toEqual(v3);
  });

  it("formats the factor, the balance and small p thresholds", () => {
    expect(formatCorroboration(1)).toBe("×2,0");
    expect(formatCorroboration(0)).toBe("×1,0");
    expect(formatBalance(0.5)).toBe("50% / 50%");
    expect(formatBalance(0)).toBe("0% / 100%");
    expect(formatThreshold(0.005, "p", 0.001)).toBe("0,005");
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
    expect(moveText(row({ status: "entered", rank_frozen: 312, rank: 4 }), 50)).toBe("hyri nga #312");
    expect(moveText(row({ status: "left", rank_frozen: 3, rank: 75 }), 50)).toBe("doli në #75");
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
