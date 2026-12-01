import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import type { User } from "../lib/api";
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
};

const flag = (code: string, triggered: boolean, strength: number, weight: number) => ({
  code,
  label: code,
  group: "tender",
  triggered,
  strength,
  weight,
  observed: null,
  threshold: null,
  evidence: null,
});

const detail = {
  tender: {
    id: 7,
    key: "SIN-T-000756",
    reference: null,
    title: "Blerje karburanti",
    status: null,
    procedure: "Procedurë e hapur",
    contract_type: null,
    announced_on: "2014-09-09",
    submission_deadline: null,
    awarded_on: null,
    ceiling: 1000,
    value: 990,
    bid_ratio: 0.99,
    num_bidders: 1,
    cpv_code: null,
    institution: { id: 1, name: "Spitali Rajonal Testesh", city: null },
    winner: { id: 2, name: "Testa SHPK", nipt: null },
  },
  bids: [],
  appeals: [],
  risk: {
    model_version: "risk-2.0-test",
    score: 97,
    level: "larte",
    rule_component: 0.475,
    anomaly_component: 0.5,
    reasons: [],
  },
  flags: [flag("single_bidder", true, 1, 0.3), flag("high_bid_ratio", true, 1, 0.25), flag("short_deadline", false, 0, 0.2)],
  network: null,
  subsector: { rules: { code: "tjeter", name: "Tjetër" }, classifier: null, agree: null },
  document: { available: false, analyses: 0 },
  disclaimer: "Rezultati tregon sinjale rreziku, jo provë korrupsioni.",
};

function mockApi() {
  const handlers: Record<string, unknown> = {
    "/api/auth/me": user,
    "/api/tenders/lookup?key=SIN-T-000756": { id: 7, key: "SIN-T-000756", title: "Blerje karburanti", has_document: false },
    "/api/tenders/7": detail,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const body = handlers[url];
      return new Response(JSON.stringify(body ?? { detail: "x" }), {
        status: body ? 200 : 404,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("Metodologjia", () => {
  it("shows the pipeline and builds the example score step by step", async () => {
    mockApi();
    const u = userEvent.setup();
    const router = createMemoryRouter(routes, { initialEntries: ["/metodologjia"] });
    render(
      <QueryClientProvider client={makeQueryClient()}>
        <RouterProvider router={router} />
      </QueryClientProvider>,
    );
    expect(await screen.findByRole("heading", { name: "Metodologjia" })).toBeInTheDocument();
    const steps = screen.getByRole("list", { name: "Hapat e analizës" });
    for (const s of ["Të dhënat", "Treguesit", "Modeli", "Rezultati"]) expect(steps).toHaveTextContent(s);

    // Step 1: the facts of the example tender.
    expect(await screen.findByText("Hapi 1. Çfarë dimë për tenderin")).toBeInTheDocument();

    // Step 2: the real indicators give 1 − 0,7 × 0,75 = 0,475, the stored value.
    await u.click(screen.getByRole("button", { name: "Para" }));
    expect(screen.getByText("0,475")).toBeInTheDocument();
    // Ticking one more indicator (weight 0,2) raises it: 1 − 0,7 × 0,75 × 0,8 = 0,58.
    await u.click(screen.getByRole("checkbox", { name: /Afat i shkurtër/ }));
    expect(screen.getByText("0,580")).toBeInTheDocument();

    // Step 4: the rank is only shown for the real indicators.
    await u.click(screen.getByRole("button", { name: "Para" }));
    await u.click(screen.getByRole("button", { name: "Para" }));
    expect(screen.getByText(/Për renditjen duhen të gjithë tenderët/)).toBeInTheDocument();
    await u.click(screen.getByRole("button", { name: "Kthe treguesit e vërtetë" }));
    expect(screen.getByText("97")).toBeInTheDocument();
    expect(screen.getAllByText(/Rrezik i lartë/).length).toBeGreaterThan(0);

    // Benchmarks are charts with a table view; technical detail sits in closed sections.
    expect(screen.getByText("Modeli i rrezikut")).toBeInTheDocument();
    expect(screen.getAllByText("Shiko si tabelë").length).toBe(3);
    expect(screen.getByText("Modeli i rrezikut v2: formula dhe peshat").closest("details")).not.toHaveAttribute("open");
  });
});
