import { QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import type { User } from "../lib/api";
import { makeQueryClient, routes } from "../routes";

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

const NOTICE =
  "Eksplorim: kjo është një renditje provë. Pikët e modelit v2 (i ngrirë) nuk ndryshojnë dhe asgjë nuk ruhet.";
const V2 = {
  weights: { single_bidder: 0.3, non_open_procedure: 0.2, bid_rotation: 0.4 },
  thresholds: { single_bidder: 1, bid_rotation: 0.25 },
  anomaly_weight: 0.1,
};
const meta = {
  exploration: true,
  stored: false,
  notice: NOTICE,
  base_version: "risk-2.0-test",
  n_tenders: 120,
  top_n: 50,
  anomaly_weight: 0.1,
  indicators: [
    {
      code: "single_bidder",
      label: "Vetëm një ofertues",
      weight: 0.3,
      fired_v2: 40,
      network: false,
      threshold: { default: 1, min: 1, max: 5, step: 1, name: "Numri i ofertave", op: "≤", unit: "count", stricter_only: false, note: null },
    },
    { code: "non_open_procedure", label: "Procedurë jo e hapur", weight: 0.2, fired_v2: 12, network: false, threshold: null },
    {
      code: "bid_rotation",
      label: "Rotacion i mundshëm i ofertave",
      weight: 0.4,
      fired_v2: 9,
      network: true,
      threshold: { default: 0.25, min: 0.01, max: 0.25, step: 0.01, name: "p", op: "≤", unit: "p", stricter_only: true, note: "Vetëm më i rreptë." },
    },
  ],
  presets: [
    { code: "v2", label: "Modeli v2 (i ngrirë)", description: "Modeli i aplikacionit.", ...V2 },
    { code: "rules_only", label: "Vetëm rregullat", description: "Pa Isolation Forest.", ...V2, anomaly_weight: 0 },
    {
      code: "no_network",
      label: "Pa rrjetin",
      description: "Pa sinjalet e rrjetit.",
      ...V2,
      weights: { ...V2.weights, bid_rotation: 0 },
    },
  ],
};

const tender = (id: number, rank_v2: number, rank: number, status: string) => ({
  id,
  key: `SIN-T-${String(id).padStart(6, "0")}`,
  title: `Tenderi ${id}`,
  subsector: "Tjetër",
  score_v2: 99,
  score: 98,
  rank_v2,
  rank,
  move: rank_v2 - rank,
  status,
});

function result(isV2: boolean) {
  const top = isV2
    ? [tender(1, 1, 1, "same"), tender(2, 2, 2, "same")]
    : [tender(3, 87, 1, "entered"), tender(1, 1, 2, "down")];
  return {
    exploration: true,
    stored: false,
    notice: NOTICE,
    base_version: "risk-2.0-test",
    is_v2: isV2,
    changed: isV2 ? [] : ["anomaly"],
    n_tenders: 120,
    top_n: 50,
    summary: {
      entered: isV2 ? 0 : 1,
      left: isV2 ? 0 : 1,
      up: 0,
      down: isV2 ? 0 : 1,
      same: isV2 ? 2 : 0,
      scores_changed: isV2 ? 0 : 80,
      high_v2: 12,
      high: 12,
      high_entered: 0,
      high_left: 0,
      spearman: isV2 ? 1 : 0.93,
    },
    fired: { single_bidder: 40, non_open_procedure: 12, bid_rotation: 9 },
    fired_v2: { single_bidder: 40, non_open_procedure: 12, bid_rotation: 9 },
    top,
    left: isV2 ? [] : [tender(2, 2, 61, "left")],
  };
}

interface Call {
  url: string;
  method: string;
  body: typeof V2 | undefined;
}

const isV2Body = (b: typeof V2 | undefined) =>
  !!b && JSON.stringify(b) === JSON.stringify(V2);

function setup() {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      const body = init?.body ? JSON.parse(init.body as string) : undefined;
      calls.push({ url, method, body });
      let out: unknown = null;
      if (url === "/api/auth/me") out = viewer;
      else if (url === "/api/whatif/meta") out = meta;
      else if (url === "/api/whatif/rank") out = result(isV2Body(body));
      return new Response(JSON.stringify(out ?? { detail: "x" }), {
        status: out ? 200 : 404,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  const router = createMemoryRouter(routes, { initialEntries: ["/eksploro"] });
  render(
    <QueryClientProvider client={makeQueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  const rankCalls = () => calls.filter((c) => c.url === "/api/whatif/rank");
  return { calls, rankCalls };
}

afterEach(() => vi.unstubAllGlobals());

describe("Eksploro modelin", () => {
  it("is labelled as exploration and starts at the frozen v2", async () => {
    const { rankCalls } = setup();
    expect(await screen.findByRole("heading", { level: 1, name: "Eksploro modelin" })).toBeInTheDocument();
    expect(screen.getByText(/Eksplorim · nuk ndryshon modelin/)).toBeInTheDocument();
    expect(screen.getByText(/Kjo është një renditje provë, jo rezultati i modelit/)).toBeInTheDocument();
    expect(screen.getByText(/Eksploron modelin e mëparshëm, v2/)).toBeInTheDocument();
    expect(await screen.findByText("Njësoj si modeli v2")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Kthehu te v2/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Modeli v2 \(i ngrirë\)/ })).toHaveAttribute("aria-pressed", "true");
    await waitFor(() => expect(rankCalls().length).toBeGreaterThan(0));
    expect(rankCalls()[0]!.body).toEqual(V2);
    // Viewers see the page too, in the main navigation.
    const nav = screen.getByRole("navigation", { name: "Navigimi kryesor" });
    expect(within(nav).getByRole("link", { name: "Eksploro modelin" })).toHaveAttribute("href", "/eksploro");
  });

  it("applies a preset, shows who entered and left, and resets to v2", async () => {
    const user = userEvent.setup();
    const { rankCalls } = setup();
    await screen.findByText("Njësoj si modeli v2");
    await user.click(screen.getByRole("button", { name: /Vetëm rregullat/ }));
    expect((await screen.findAllByText("Tenderi 3", { selector: "a" })).length).toBe(2); // entered + top 50
    expect(rankCalls().at(-1)!.body!.anomaly_weight).toBe(0);
    expect(screen.getByRole("button", { name: /Vetëm rregullat/ })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getAllByText("hyri nga #87")).toHaveLength(2);
    expect(screen.getByText("doli në #61")).toBeInTheDocument();
    // The label sits in the sticky bar and on the results.
    expect(screen.getAllByText(/Eksplorim, nuk ruhet/i)).toHaveLength(2);
    expect(screen.getByRole("img", { name: /1 tenderë hynë në 50 të parët, 1 dolën/ })).toBeInTheDocument();

    const reset = screen.getByRole("button", { name: /Kthehu te v2/ });
    expect(reset).toBeEnabled();
    await user.click(reset);
    expect(await screen.findByText("Njësoj si modeli v2")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Kthehu te v2/ })).toBeDisabled();
  });

  it("sends a moved slider and can put one indicator back", async () => {
    const { rankCalls } = setup();
    await screen.findByText("Njësoj si modeli v2");
    fireEvent.change(screen.getByLabelText(/Pragu: p ≤/), { target: { value: "0.1" } });
    await waitFor(() => expect(rankCalls().at(-1)!.body!.thresholds.bid_rotation).toBe(0.1));
    expect(screen.getByText("Vetëm më i rreptë.")).toBeInTheDocument();
    const back = screen.getByRole("button", { name: "Kthe te v2: Rotacion i mundshëm i ofertave" });
    fireEvent.click(back);
    // Back at v2: the v2 result is already cached, so no new request is needed.
    expect(await screen.findByText("Njësoj si modeli v2")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Kthehu te v2/ })).toBeDisabled();
  });

  it("only reads: GET the settings, POST to compute, nothing else", async () => {
    const user = userEvent.setup();
    const { calls } = setup();
    await screen.findByText("Njësoj si modeli v2");
    await user.click(screen.getByRole("button", { name: /Pa rrjetin/ }));
    await screen.findAllByText("Tenderi 3", { selector: "a" });
    const writes = calls.filter((c) => c.method !== "GET");
    expect(writes.every((c) => c.url === "/api/whatif/rank" && c.method === "POST")).toBe(true);
  });
});
