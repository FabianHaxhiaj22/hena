import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import type { User } from "../lib/api";
import { makeQueryClient, routes } from "../routes";

/** Every regex metacharacter escaped, backslash included, so a label matches literally. */
const escapeRegExp = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

const viewer: User = {
  id: 1,
  username: "vera",
  display_name: "Vera",
  role: "viewer",
  is_active: true,
  must_change_password: false,
  created_at: "2026-01-01T10:00:00Z",
  last_login_at: null,
  tour_seen_at: "2026-01-02T10:00:00Z",
};

const notice = (m: string) =>
  `Eksplorim: kjo është një renditje provë. Pikët e modelit ${m} (i ngrirë) nuk ndryshojnë dhe asgjë nuk ruhet.`;
const V2 = {
  weights: { single_bidder: 0.3, non_open_procedure: 0.2, bid_rotation: 0.4 },
  thresholds: { single_bidder: 1, bid_rotation: 0.25 },
  anomaly_weight: 0.1,
};
const V3 = {
  weights: { single_bidder: 0.3, non_open_procedure: 0.2, bid_rotation: 0.5 },
  thresholds: { single_bidder: 1, bid_rotation: 0.01 },
  anomaly_weight: 0.1,
  corroboration: 1,
  overall_weight: 0.5,
};
const FROZEN = { v2: V2, v3: V3 };

const indicators = (m: "v2" | "v3") => [
  {
    code: "single_bidder",
    label: "Vetëm një ofertues",
    weight: 0.3,
    fired_frozen: 40,
    network: false,
    family: m === "v3" ? "competition" : null,
    threshold: { default: 1, min: 1, max: 5, step: 1, name: "Numri i ofertave", op: "≤", unit: "count", stricter_only: false, note: null },
  },
  {
    code: "non_open_procedure",
    label: "Procedurë jo e hapur",
    weight: 0.2,
    fired_frozen: 12,
    network: false,
    family: m === "v3" ? "competition" : null,
    threshold: null,
  },
  {
    code: "bid_rotation",
    label: m === "v3" ? "Kompani që fitojnë me radhë te i njëjti institucion" : "Rotacion i mundshëm i ofertave",
    weight: m === "v3" ? 0.5 : 0.4,
    fired_frozen: 9,
    network: true,
    family: m === "v3" ? "collusion" : null,
    threshold:
      m === "v3"
        ? { default: 0.01, min: 0.001, max: 0.01, step: 0.001, name: "p e rregulluar", op: "≤", unit: "p", stricter_only: true, note: "Vetëm më i rreptë (v3)." }
        : { default: 0.25, min: 0.01, max: 0.25, step: 0.01, name: "p", op: "≤", unit: "p", stricter_only: true, note: "Vetëm më i rreptë." },
  },
];

const metaV2 = {
  exploration: true,
  stored: false,
  notice: notice("v2"),
  model: "v2",
  base_version: "risk-2.0-test",
  n_tenders: 120,
  top_n: 50,
  anomaly_weight: 0.1,
  indicators: indicators("v2"),
  presets: [
    { code: "v2", label: "Modeli v2 (i ngrirë)", description: "Modeli i mëparshëm.", ...V2 },
    { code: "rules_only", label: "Vetëm rregullat", description: "Pa Isolation Forest.", ...V2, anomaly_weight: 0 },
    { code: "no_network", label: "Pa rrjetin", description: "Pa sinjalet e rrjetit.", ...V2, weights: { ...V2.weights, bid_rotation: 0 } },
  ],
};
const metaV3 = {
  ...metaV2,
  notice: notice("v3"),
  model: "v3",
  base_version: "risk-3.0-test",
  indicators: indicators("v3"),
  presets: [
    { code: "v3", label: "Modeli v3 (i ngrirë)", description: "Modeli i aplikacionit.", ...V3 },
    { code: "rules_only", label: "Vetëm rregullat", description: "Pa Isolation Forest.", ...V3, anomaly_weight: 0 },
    { code: "no_network", label: "Pa rrjetin", description: "Pa sinjalet e rrjetit.", ...V3, weights: { ...V3.weights, bid_rotation: 0 } },
    { code: "within_subsector", label: "Vetëm brenda nënsektorit", description: "Si te v2.", ...V3, overall_weight: 0 },
  ],
  corroboration: { default: 1, min: 0, max: 3, step: 0.1 },
  overall_weight: { default: 0.5, min: 0, max: 1, step: 0.05 },
};

const tender = (id: number, rank_frozen: number, rank: number, status: string) => ({
  id,
  key: `SIN-T-${String(id).padStart(6, "0")}`,
  title: `Tenderi ${id}`,
  subsector: "Tjetër",
  score_frozen: 99,
  score: 98,
  rank_frozen,
  rank,
  move: rank_frozen - rank,
  status,
});

function result(model: "v2" | "v3", frozen: boolean) {
  const top = frozen
    ? [tender(1, 1, 1, "same"), tender(2, 2, 2, "same")]
    : [tender(3, 87, 1, "entered"), tender(1, 1, 2, "down")];
  return {
    exploration: true,
    stored: false,
    notice: notice(model),
    model,
    base_version: model === "v3" ? "risk-3.0-test" : "risk-2.0-test",
    is_frozen: frozen,
    changed: frozen ? [] : ["anomaly"],
    n_tenders: 120,
    top_n: 50,
    summary: {
      entered: frozen ? 0 : 1,
      left: frozen ? 0 : 1,
      up: 0,
      down: frozen ? 0 : 1,
      same: frozen ? 2 : 0,
      scores_changed: frozen ? 0 : 80,
      high_frozen: 12,
      high: 12,
      high_entered: 0,
      high_left: 0,
      spearman: frozen ? 1 : 0.93,
    },
    fired: { single_bidder: 40, non_open_procedure: 12, bid_rotation: 9 },
    fired_frozen: { single_bidder: 40, non_open_procedure: 12, bid_rotation: 9 },
    top,
    left: frozen ? [] : [tender(2, 2, 61, "left")],
  };
}

type Body = Record<string, unknown> & { model: "v2" | "v3"; thresholds: Record<string, number> };

interface Call {
  url: string;
  method: string;
  body: Body | undefined;
}

const isFrozenBody = (b: Body | undefined) => {
  if (!b) return false;
  const { model, ...rest } = b;
  return JSON.stringify(rest) === JSON.stringify(FROZEN[model]);
};

function setup(path = "/eksploro") {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      const body = init?.body ? JSON.parse(init.body as string) : undefined;
      calls.push({ url, method, body });
      let out: unknown = null;
      if (url === "/api/auth/me") out = viewer;
      else if (url === "/api/whatif/meta") out = metaV3;
      else if (url === "/api/whatif/meta?model=v2") out = metaV2;
      else if (url === "/api/whatif/rank") out = result(body.model, isFrozenBody(body));
      return new Response(JSON.stringify(out ?? { detail: "x" }), {
        status: out ? 200 : 404,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(
    <QueryClientProvider client={makeQueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  const rankCalls = () => calls.filter((c) => c.url === "/api/whatif/rank");
  return { calls, rankCalls, router };
}

afterEach(() => vi.unstubAllGlobals());

describe("Eksploro modelin", () => {
  it("is labelled as exploration and starts at the frozen v3", async () => {
    const { rankCalls } = setup();
    expect(await screen.findByRole("heading", { level: 1, name: "Eksploro modelin" })).toBeInTheDocument();
    expect(screen.getByText(/Eksplorim · nuk ndryshon modelin/)).toBeInTheDocument();
    expect(screen.getByText(/Kjo është një renditje provë, jo rezultati i modelit/)).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /Modeli v3/ })).toBeChecked();
    expect(screen.queryByText(/Eksploron modelin e mëparshëm/)).not.toBeInTheDocument();
    expect(await screen.findByText("Njësoj si modeli v3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Kthehu te v3/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Modeli v3 \(i ngrirë\)/ })).toHaveAttribute("aria-pressed", "true");
    await waitFor(() => expect(rankCalls().length).toBeGreaterThan(0));
    expect(rankCalls()[0]!.body).toEqual({ model: "v3", ...V3 });
    // The v3 knobs: families on the indicators, corroboration and the rank balance.
    expect(screen.getAllByText("Konkurrenca").length).toBe(2);
    expect(screen.getByLabelText(/Sa vlen çdo familje pas më të fortës/)).toHaveValue("1");
    expect(screen.getByText("×2,0")).toBeInTheDocument();
    expect(screen.getByLabelText(/E përgjithshme \/ brenda nënsektorit/)).toHaveValue("0.5");
    expect(screen.getByText("Vetëm më i rreptë (v3).")).toBeInTheDocument();
    // Viewers see the page too, in the main navigation.
    const nav = screen.getByRole("navigation", { name: "Navigimi kryesor" });
    expect(within(nav).getByRole("link", { name: "Eksploro modelin" })).toHaveAttribute("href", "/eksploro");
  });

  it("offers the four v3 presets; within the subsector sends overall_weight 0", async () => {
    const user = userEvent.setup();
    const { rankCalls } = setup();
    await screen.findByText("Njësoj si modeli v3");
    for (const name of ["Modeli v3 (i ngrirë)", "Vetëm rregullat", "Pa rrjetin", "Vetëm brenda nënsektorit"])
      expect(screen.getByRole("button", { name: new RegExp(escapeRegExp(name)) })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Vetëm brenda nënsektorit/ }));
    await waitFor(() => expect(rankCalls().at(-1)!.body!.overall_weight).toBe(0));
    expect(screen.getByRole("button", { name: /Vetëm brenda nënsektorit/ })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("0% / 100%")).toBeInTheDocument();
  });

  it("applies a preset, shows who entered and left, and resets to v3", async () => {
    const user = userEvent.setup();
    const { rankCalls } = setup();
    await screen.findByText("Njësoj si modeli v3");
    await user.click(screen.getByRole("button", { name: /Vetëm rregullat/ }));
    expect((await screen.findAllByText("Tenderi 3", { selector: "a" })).length).toBe(2); // entered + top 50
    expect(rankCalls().at(-1)!.body!.anomaly_weight).toBe(0);
    expect(screen.getByRole("button", { name: /Vetëm rregullat/ })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getAllByText("hyri nga #87")).toHaveLength(2);
    expect(screen.getByText("doli në #61")).toBeInTheDocument();
    // The label sits in the sticky bar and on the results.
    expect(screen.getAllByText(/Eksplorim, nuk ruhet/i)).toHaveLength(2);
    expect(screen.getByRole("img", { name: /1 tenderë hynë në 50 të parët, 1 dolën/ })).toBeInTheDocument();

    const reset = screen.getByRole("button", { name: /Kthehu te v3/ });
    expect(reset).toBeEnabled();
    await user.click(reset);
    expect(await screen.findByText("Njësoj si modeli v3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Kthehu te v3/ })).toBeDisabled();
  });

  it("sends a moved slider and can put one knob back", async () => {
    const { rankCalls } = setup();
    await screen.findByText("Njësoj si modeli v3");
    fireEvent.change(screen.getByLabelText(/Pragu: p e rregulluar ≤/), { target: { value: "0.005" } });
    await waitFor(() => expect(rankCalls().at(-1)!.body!.thresholds.bid_rotation).toBe(0.005));
    expect(screen.getByText("0,005")).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "Kthe te v3: Kompani që fitojnë me radhë te i njëjti institucion" }),
    );
    expect(await screen.findByText("Njësoj si modeli v3")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Sa vlen çdo familje/), { target: { value: "0" } });
    await waitFor(() => expect(rankCalls().at(-1)!.body!.corroboration).toBe(0));
    expect(screen.getByText("×1,0")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Kthe te v3: Prova nga një familje tjetër" }));
    // Back at v3: the frozen result is already cached, so no new request is needed.
    expect(await screen.findByText("Njësoj si modeli v3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Kthehu te v3/ })).toBeDisabled();
  });

  it("switches to v2, kept in the URL, with v2's own presets and no v3 knobs", async () => {
    const user = userEvent.setup();
    const { rankCalls, router } = setup();
    await screen.findByText("Njësoj si modeli v3");
    await user.click(screen.getByRole("radio", { name: /Modeli v2/ }));
    expect(router.state.location.search).toBe("?model=v2");
    expect(await screen.findByText("Njësoj si modeli v2")).toBeInTheDocument();
    expect(screen.getByText(/Eksploron modelin e mëparshëm, v2/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Kthehu te v2/ })).toBeDisabled();
    expect(screen.queryByRole("button", { name: /Vetëm brenda nënsektorit/ })).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Sa vlen çdo familje/)).not.toBeInTheDocument();
    expect(rankCalls().at(-1)!.body).toEqual({ model: "v2", ...V2 });
    fireEvent.change(screen.getByLabelText(/Pragu: p ≤/), { target: { value: "0.1" } });
    await waitFor(() => expect(rankCalls().at(-1)!.body!.thresholds.bid_rotation).toBe(0.1));
    expect(screen.getByText("Vetëm më i rreptë.")).toBeInTheDocument();
  });

  it("opens on v2 from the URL", async () => {
    setup("/eksploro?model=v2");
    expect(await screen.findByText("Njësoj si modeli v2")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /Modeli v2/ })).toBeChecked();
  });

  it("keeps the results panel below the sticky bar and draws the rank chart at the panel's width", async () => {
    // jsdom has no layout: the bar reports 90 px (it wrapped to two lines) and the chart's box
    // 1200 px, as a browser would on a wide screen.
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(private cb: () => void) {}
        observe() {
          this.cb();
        }
        disconnect() {}
      },
    );
    const rect = vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
      const height = this.getAttribute("role") === "status" ? 90 : 0;
      const width = this.dataset.testid === "rank-chart" ? 1200 : 0;
      return { x: 0, y: 0, top: 0, left: 0, right: width, bottom: height, width, height, toJSON: () => ({}) };
    });
    setup();
    await screen.findByText("Njësoj si modeli v3");
    const panel = screen.getByTestId("whatif-results");
    await waitFor(() => expect(panel.style.getPropertyValue("--wi-bar")).toBe("90px"));
    expect(panel).toHaveClass("lg:sticky", "lg:top-[calc(5rem+var(--wi-bar))]");
    // One SVG unit per pixel: the chart fills the panel instead of stopping at a fixed width.
    const chart = within(screen.getByTestId("rank-chart")).getByRole("img");
    expect(chart).toHaveAttribute("viewBox", "0 0 1200 380");
    rect.mockRestore();
  });

  it("only reads: GET the settings, POST to compute, nothing else", async () => {
    const user = userEvent.setup();
    const { calls } = setup();
    await screen.findByText("Njësoj si modeli v3");
    await user.click(screen.getByRole("button", { name: /Pa rrjetin/ }));
    await screen.findAllByText("Tenderi 3", { selector: "a" });
    const writes = calls.filter((c) => c.method !== "GET");
    expect(writes.every((c) => c.url === "/api/whatif/rank" && c.method === "POST")).toBe(true);
  });
});
