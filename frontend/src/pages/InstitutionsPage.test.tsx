import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import type { User } from "../lib/api";
import type { TrendRule, TrendYear } from "../lib/trends";
import { makeQueryClient, routes } from "../routes";

const user: User = {
  id: 1,
  username: "ana",
  display_name: null,
  role: "viewer",
  is_active: true,
  must_change_password: false,
  created_at: "2026-01-01T10:00:00Z",
  last_login_at: null,
  tour_seen_at: "2026-01-02T10:00:00Z",
};

const row = {
  id: 3,
  name: "Spitali Rajonal Testesh",
  city: null,
  tenders: 20,
  value: 1000,
  avg_score: 61.5,
  high_share: 0.2,
  single_bid_share: 0.3,
  hhi: 0.4,
  top1_share: 0.5,
  top1: { id: 2, name: "Testa SHPK" },
  topk_share: 0.8,
  top_k: 3,
  n_suppliers: 4,
  effective_suppliers: 2.5,
  rotation_pairs: 0,
  community: 0,
  trend: [
    { year: 2023, avg_score: 50, tenders: 10, enough: true, jump: false },
    { year: 2024, avg_score: 90, tenders: 2, enough: false, jump: false },
    { year: 2025, avg_score: 80, tenders: 8, enough: true, jump: true },
  ],
  recent_jumps: [
    { year: 2025, metric: "avg_score" },
    { year: 2025, metric: "single_bid_share" },
  ],
};

const quiet = { ...row, id: 4, name: "Qendra Shëndetësore Provë", trend: [], recent_jumps: [] };

const rule: TrendRule = {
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

const none = { tenders: null, single_bid_share: null, avg_score: null, top1_share: null };
const usual = {
  tenders: { mean: 10, sd: 1, threshold: 15, years: 3 },
  single_bid_share: { mean: 0.2, sd: 0.02, threshold: 0.3, years: 3 },
  avg_score: { mean: 50, sd: 2, threshold: 60, years: 3 },
  top1_share: { mean: 0.3, sd: 0.05, threshold: 0.4, years: 3 },
};
const year = (y: number, tenders: number, avg: number, extra: Partial<TrendYear> = {}): TrendYear => ({
  year: y,
  tenders,
  enough: tenders >= 5,
  avg_score: avg,
  single_bid_share: 0.2,
  top1_share: 0.3,
  top1: { id: 2, name: "Testa SHPK" },
  jumps: [],
  usual: none,
  ...extra,
});
const trends = {
  id: 3,
  name: row.name,
  years: [
    year(2020, 10, 50),
    year(2021, 10, 51),
    year(2022, 10, 49),
    year(2023, 2, 95, { usual }), // small: greyed, never marked
    year(2024, 10, 75, { usual, jumps: ["avg_score"] }),
  ],
  recent_from: 2023,
  recent_jumps: [{ year: 2024, metric: "avg_score" }],
  rule,
  model_version: "risk-2.0-test",
};

const detail = {
  ...row,
  rank: 1,
  ranked: 5,
  risk: { scored: 20, avg_score: 61.5, levels: {}, flags: [] },
  by_year: [],
  suppliers: [],
  rotation: [],
  appeals: { total: 0, upheld: 0 },
  model_version: "risk-2.0-test",
  graph_version: null,
};

function stub() {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      calls.push(url);
      const body =
        url === "/api/auth/me"
          ? user
          : url.startsWith("/api/institutions?")
            ? {
                items: url.includes("jump=true") ? [row] : [row, quiet],
                model_version: "risk-2.0-test",
                recent_from: 2023,
                rule,
              }
            : url === "/api/institutions/3/trends"
              ? trends
              : url === "/api/institutions/3"
                ? detail
                : url.startsWith("/api/tenders?")
                  ? { total: 0, page: 1, page_size: 10, pages: 1, model_version: null, items: [] }
                  : null;
      return new Response(JSON.stringify(body ?? { detail: "x" }), {
        status: body ? 200 : 404,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  return calls;
}

function show(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(
    <QueryClientProvider client={makeQueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return router;
}

afterEach(() => vi.unstubAllGlobals());

describe("Institucionet", () => {
  it("explains HHI next to its sort button, never inside it", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) => {
        const body =
          url === "/api/auth/me"
            ? user
            : url.startsWith("/api/institutions?")
              ? { items: [row], model_version: "risk-2.0-test" }
              : null;
        return new Response(JSON.stringify(body ?? { detail: "x" }), {
          status: body ? 200 : 404,
          headers: { "Content-Type": "application/json" },
        });
      }),
    );
    const router = createMemoryRouter(routes, { initialEntries: ["/institucionet"] });
    render(
      <QueryClientProvider client={makeQueryClient()}>
        <RouterProvider router={router} />
      </QueryClientProvider>,
    );
    expect(await screen.findByRole("link", { name: "Spitali Rajonal Testesh" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "HHI" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByRole("button", { name: "?" })).toBeInTheDocument();
    // A button inside a button is invalid HTML (and React warns about it).
    expect(document.querySelector("button button")).toBeNull();
  });

  it("shows a sparkline of average risk per year and the recent unusual years", async () => {
    stub();
    show("/institucionet");
    const link = await screen.findByRole("link", { name: "Spitali Rajonal Testesh" });
    const tr = link.closest("tr")!;
    const spark = within(tr).getByRole("img", { name: /^Rreziku mesatar sipas vitit/ });
    expect(spark).toHaveAccessibleName(
      "Rreziku mesatar sipas vitit: 50,0 në 2023, 80,0 në 2025; vit i pazakontë: 2025.",
    );
    expect(spark.querySelectorAll("[data-kind=grey]")).toHaveLength(1); // 2024: small, shown grey
    expect(spark.querySelectorAll("[data-kind=jump]")).toHaveLength(1);
    expect(within(tr).getByText("2025: rreziku, një ofertues")).toBeInTheDocument();
    const other = screen.getByRole("link", { name: "Qendra Shëndetësore Provë" }).closest("tr")!;
    expect(within(other).queryByText(/▲/)).toBeNull();
  });

  it("filters to institutions with a recent marked jump, kept in the URL", async () => {
    const calls = stub();
    const router = show("/institucionet");
    await screen.findByRole("link", { name: "Qendra Shëndetësore Provë" });
    fireEvent.click(screen.getByRole("checkbox", { name: "Me rritje të dukshme" }));
    expect(await screen.findByTestId("rising-note")).toHaveTextContent("që nga 2023");
    expect(router.state.location.search).toBe("?rritje=1");
    expect(calls.some((u) => u.startsWith("/api/institutions?") && u.includes("jump=true"))).toBe(true);
    expect(screen.queryByRole("link", { name: "Qendra Shëndetësore Provë" })).toBeNull();
    expect(screen.getByRole("link", { name: "Spitali Rajonal Testesh" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("checkbox", { name: "Me rritje të dukshme" }));
    expect(await screen.findByRole("link", { name: "Qendra Shëndetësore Provë" })).toBeInTheDocument();
    expect(router.state.location.search).toBe("");
  });
});

describe("Institucioni: Si ka ndryshuar", () => {
  it("draws four yearly charts, greys small years and marks the unusual ones", async () => {
    stub();
    show("/institucionet/3");
    expect(await screen.findByRole("heading", { name: "Si ka ndryshuar" })).toBeInTheDocument();
    expect(await screen.findByTestId("trend-summary")).toHaveTextContent("Vite të pazakonta: 2024: rreziku");
    for (const t of ["Numri i tenderëve", "Me një ofertues", "Rreziku mesatar", "Furnitori kryesor"])
      expect(screen.getByRole("region", { name: t })).toBeInTheDocument();

    const risk = screen.getByRole("region", { name: "Rreziku mesatar" });
    expect(within(risk).getByLabelText("2024: 75,0, vit i pazakontë")).toBeInTheDocument();
    // 2023 has 2 tenders and a higher score, but it is only greyed, never marked
    expect(within(risk).getByLabelText("2023: 95,0")).toBeInTheDocument();
    expect(risk.querySelectorAll("[data-marked]")).toHaveLength(1);
    expect(risk.querySelectorAll("[data-muted]")).toHaveLength(1);
    // only the metric that jumped is marked
    const single = screen.getByRole("region", { name: "Me një ofertues" });
    expect(single.querySelectorAll("[data-marked]")).toHaveLength(0);
  });

  it("explains the rule in one sentence, with the detail in a tooltip", async () => {
    stub();
    show("/institucionet/3");
    const term = await screen.findByRole("button", { name: "i pazakontë" });
    expect(term.closest("p")).toHaveTextContent(
      "Një vit shënohet si i pazakontë kur një tregues del qartë mbi nivelin e zakonshëm të këtij institucioni në vitet e mëparshme.",
    );
    fireEvent.mouseEnter(term);
    const tip = await screen.findByRole("tooltip");
    expect(tip).toHaveTextContent("të paktën 5 tenderë");
    expect(tip).toHaveTextContent("+ 2 devijime standarde");
    expect(screen.getByText(/Vitet me më pak se 5 tenderë janë në gri/)).toBeInTheDocument();
  });

  it("shows the usual level and the threshold in the table view", async () => {
    stub();
    show("/institucionet/3");
    const risk = await screen.findByRole("region", { name: "Rreziku mesatar" });
    const rows = within(risk).getAllByRole("row");
    expect(rows[0]).toHaveTextContent("VitiRreziku mesatarTenderëZakonishtPraguShënim");
    const cells = (y: string) =>
      within(rows.find((r) => r.textContent?.startsWith(y))!)
        .getAllByRole("cell")
        .map((c) => c.textContent);
    expect(cells("2024")).toEqual(["2024", "75,0", "10", "50,0", "60,0", "I pazakontë"]);
    expect(cells("2022")).toEqual(["2022", "49,0", "10", "—", "—", "Pa vite të mjaftueshme për krahasim"]);
    expect(rows.find((r) => r.textContent?.startsWith("2023"))).toHaveTextContent("Pak tenderë: nuk krahasohet");
  });
});
