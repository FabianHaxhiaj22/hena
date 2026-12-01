import { fillYears, niceTicks } from "./chart";
import { countActive, exportPath, filterParams, searchApiPath, searchLink } from "./platform";

describe("search filters in the URL", () => {
  it("keeps only known filters, repeated ones included, and drops the page", () => {
    const sp = new URLSearchParams(
      "flag=bid_rotation&flag=single_bidder&level=larte&page=3&utm=x&q=reagent&institution=7",
    );
    const f = filterParams(sp);
    expect(f.getAll("flag")).toEqual(["bid_rotation", "single_bidder"]);
    expect(f.get("level")).toBe("larte");
    expect(f.get("page")).toBeNull();
    expect(f.get("utm")).toBeNull();
    expect(f.get("q")).toBe("reagent");
  });

  it("builds the API path with page and page size", () => {
    const path = searchApiPath(new URLSearchParams("subsector=laboratori&page=2"), 25);
    expect(path).toBe("/api/tenders?subsector=laboratori&page=2&page_size=25");
    expect(searchApiPath(new URLSearchParams("page=-4"))).toContain("page=1&");
  });

  it("exports with the same filters but without paging", () => {
    expect(exportPath(new URLSearchParams("level=larte&page=9"))).toBe(
      "/api/tenders/export.csv?level=larte",
    );
    expect(exportPath(new URLSearchParams())).toBe("/api/tenders/export.csv");
  });

  it("counts active filters, not the sort order", () => {
    expect(countActive(new URLSearchParams("sort=date_asc"))).toBe(0);
    expect(countActive(new URLSearchParams("flag=a&flag=b&company=3"))).toBe(3);
  });

  it("links to a filtered search", () => {
    expect(searchLink({ company: 12, flag: "repeat_winner" })).toBe(
      "/tenderet?company=12&flag=repeat_winner",
    );
    expect(searchLink({ level: ["larte", "mesem"] })).toBe("/tenderet?level=larte&level=mesem");
  });
});

describe("chart helpers", () => {
  it("rounds axis ticks", () => {
    expect(niceTicks(0)).toEqual([0]);
    expect(niceTicks(380)).toEqual([0, 100, 200, 300, 400]);
    expect(niceTicks(7)).toEqual([0, 2, 4, 6, 8]);
  });

  it("fills years without tenders with zeros", () => {
    const row = (year: number, tenders: number) => ({
      year,
      tenders,
      value: tenders,
      avg_score: 50,
      single_bid_share: 0,
      high: 0,
    });
    const out = fillYears([row(2019, 2), row(2022, 4)]);
    expect(out.map((r) => [r.year, r.tenders])).toEqual([
      [2019, 2],
      [2020, 0],
      [2021, 0],
      [2022, 4],
    ]);
    expect(fillYears([])).toEqual([]);
  });
});
