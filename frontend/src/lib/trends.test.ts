import {
  describeJumps,
  formatMetric,
  RULE_SENTENCE,
  ruleDetail,
  sparkGeometry,
  sparkLabel,
  type SparkPoint,
  type TrendRule,
} from "./trends";

const NBSP = String.fromCharCode(0xa0);

const RULE: TrendRule = {
  min_tenders: 5,
  min_baseline_years: 3,
  z: 2,
  recent_years: 3,
  metrics: [
    { code: "tenders", label: "Numri i tenderëve", unit: "count", min_gap: 5 },
    { code: "single_bid_share", label: "Me një ofertues", unit: "share", min_gap: 0.1 },
    { code: "avg_score", label: "Rreziku mesatar", unit: "score", min_gap: 10 },
    { code: "top1_share", label: "Pjesa e furnitorit kryesor", unit: "share", min_gap: 0.1 },
  ],
};

const p = (year: number, avg_score: number | null, tenders: number, jump = false): SparkPoint => ({
  year,
  avg_score,
  tenders,
  enough: tenders >= 5,
  jump,
});

describe("the rule's wording", () => {
  it("is one plain sentence", () => {
    expect(RULE_SENTENCE.split(". ").length).toBe(1);
    expect(RULE_SENTENCE).toMatch(/^Një vit shënohet si i pazakontë kur .* vitet e mëparshme\.$/);
  });

  it("puts the technical detail, from the backend's constants, in the tooltip", () => {
    const d = ruleDetail(RULE);
    expect(d).toContain("të paktën 5 tenderë");
    expect(d).toContain("duhen të paktën 3");
    expect(d).toContain("+ 2 devijime standarde");
    expect(d).toContain("numri i tenderëve +5");
    expect(d).toContain("një ofertues +10 pikë përqindjeje");
    expect(d).toContain("rreziku +10 pikë");
    expect(ruleDetail({ ...RULE, min_tenders: 8 })).toContain("të paktën 8 tenderë");
  });
});

describe("formats", () => {
  it("by unit", () => {
    expect(formatMetric("share", 0.256)).toBe("26%");
    expect(formatMetric("score", 61.25)).toBe("61,3");
    expect(formatMetric("count", 1200)).toBe(`1${NBSP}200`);
    expect(formatMetric("share", null)).toBe("—");
  });

  it("lists the jumps by year", () => {
    expect(
      describeJumps([
        { year: 2025, metric: "single_bid_share" },
        { year: 2024, metric: "avg_score" },
        { year: 2025, metric: "avg_score" },
      ]),
    ).toBe("2024: rreziku · 2025: një ofertues, rreziku");
  });
});

describe("sparkline", () => {
  it("joins only years with enough tenders and keeps small years as grey dots", () => {
    const g = sparkGeometry([p(2013, 50, 10), p(2014, 60, 10), p(2015, 90, 2), p(2016, 40, 10), p(2017, null, 0)], 100, 20, 0);
    // 2015 is small: the line breaks there, and it becomes a grey dot, not hidden
    expect(g.segments).toEqual(["0.0,10.0 25.0,8.0", "75.0,12.0"]);
    expect(g.dots).toHaveLength(1);
    expect(g.dots[0]).toMatchObject({ x: 50, year: 2015, kind: "grey" });
    expect(g.dots[0]!.y).toBeCloseTo(2);
    expect(g.midY).toBe(10);
  });

  it("marks unusual years in red, never a small one", () => {
    const g = sparkGeometry([p(2013, 50, 10), p(2014, 80, 10, true), p(2015, 95, 3)], 100, 20, 0);
    expect(g.dots.map((d) => [d.year, d.kind])).toEqual([
      [2014, "jump"],
      [2015, "grey"],
    ]);
  });

  it("uses the fixed 0–100 scale", () => {
    const g = sparkGeometry([p(2013, 0, 10), p(2014, 100, 10)], 10, 10, 0);
    expect(g.segments).toEqual(["0.0,10.0 10.0,0.0"]);
  });

  it("is described in words", () => {
    expect(sparkLabel([p(2013, 50, 10), p(2014, 90, 2), p(2015, 72, 10, true)])).toBe(
      "Rreziku mesatar sipas vitit: 50,0 në 2013, 72,0 në 2015; vit i pazakontë: 2015.",
    );
    expect(sparkLabel([p(2013, 50, 2)])).toContain("asnjë vit me mjaftueshëm tenderë");
  });
});
