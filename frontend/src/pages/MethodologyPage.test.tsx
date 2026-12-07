import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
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
  model: "v3",
  tender: {
    id: 7,
    key: "SIN-T-004362",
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
    model_version: "risk-3.0-test",
    score: 97,
    level: "larte",
    rule_component: 0.681,
    anomaly_component: 0.5,
    reasons: [],
  },
  flags: [flag("single_bidder", true, 1, 0.3), flag("split_purchase", true, 1, 0.35), flag("short_deadline", false, 0, 0.2)],
  network: null,
  subsector: { rules: { code: "tjeter", name: "Tjetër" }, classifier: null, agree: null },
  document: { available: false, analyses: 0 },
  disclaimer: "Rezultati tregon sinjale rreziku, jo provë korrupsioni.",
};

function mockApi() {
  const handlers: Record<string, unknown> = {
    "/api/auth/me": user,
    "/api/tenders/lookup?key=SIN-T-004362": { id: 7, key: "SIN-T-004362", title: "Blerje karburanti", has_document: false },
    "/api/tenders/7": detail,
    "/api/risk/meta": {
      model_version: "risk-3.0-test",
      graph_version: "graph-1.2-test",
      levels: [],
      flags: [
        { code: "single_bidder", label: "Vetëm një ofertues", group: "tender" },
        { code: "split_purchase", label: "Blerje të copëzuara", group: "tender" },
      ],
      subsectors: [],
      weights: { single_bidder: 0.3, split_purchase: 0.35 },
      disclaimer: "",
    },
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

    // Step 2 (v3): two families (competition, splitting), so the weaker one counts double:
    // 1 − exp(−(ln(1/0,65) + 2 × ln(1/0,7))) = 0,681, the stored value.
    await u.click(screen.getByRole("button", { name: "Para" }));
    expect(screen.getByText("0,681")).toBeInTheDocument();
    // A short deadline joins the competition family, which becomes the strongest one, so
    // splitting now counts double: 1 − exp(−(ln(1/0,7) + ln(1/0,8) + 2 × ln(1/0,65))) = 0,763.
    await u.click(screen.getByRole("checkbox", { name: /Afat i shkurtër/ }));
    expect(screen.getByText("0,763")).toBeInTheDocument();
    // Step 3 names each family and marks the one counted double.
    await u.click(screen.getByRole("button", { name: "Para" }));
    expect(screen.getByText(/Copëzimi: 0,431 × 2/)).toBeInTheDocument();
    await u.click(screen.getByRole("button", { name: "Mbrapa" }));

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
    expect(screen.getByText("Modeli i rrezikut v3: formula dhe peshat").closest("details")).not.toHaveAttribute("open");
    expect(screen.getByText("Kufizimet e modelit v3")).toBeInTheDocument();
    expect(screen.getAllByText("v3 (në përdorim)").length).toBeGreaterThan(0);

    // Opened on a wide screen, the explanation and the weights table sit side by side: the
    // text in the first column, the table in the second (not under the text).
    await u.click(screen.getByText("Modeli i rrezikut v3: formula dhe peshat"));
    const model = screen.getByText("Modeli i rrezikut v3: formula dhe peshat").closest("details")!;
    expect(model).toHaveAttribute("open");
    const [text, aside] = Array.from(within(model).getByTestId("more-body").children);
    expect(text).toHaveClass("max-w-measure");
    expect(text).toHaveTextContent("Familjet e provave");
    expect(text!.querySelector("table")).toBeNull();
    expect(within(aside as HTMLElement).getByRole("table")).toHaveTextContent("Pesha");

    // The limitations are laid out across the row, and the network section pairs its text with
    // the three indicators.
    await u.click(screen.getByText("Kufizimet e modelit v3"));
    await u.click(screen.getByText("Rrjeti i kompanive"));
    expect(within(screen.getByRole("list", { name: "Kufizimet e modelit v3" })).getAllByRole("listitem")).toHaveLength(4);
    expect(within(screen.getByRole("list", { name: "Treguesit nga rrjeti" })).getAllByRole("listitem")).toHaveLength(3);
  });
});
