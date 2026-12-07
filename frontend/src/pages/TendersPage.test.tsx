import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import { RiskLevel } from "../components/RiskLevel";
import { makeQueryClient } from "../routes";
import { TendersPage } from "./TendersPage";

const META = {
  model_version: "risk-2.0-test",
  models: [
    { code: "v2", label: "v2", version: "risk-2.0-test" },
    { code: "v3", label: "v3", version: "risk-3.0-test" },
  ],
  graph_version: "graph-test",
  levels: [],
  flags: [
    { code: "single_bidder", label: "Vetëm një ofertues", group: "tender" },
    { code: "bid_rotation", label: "Rotacion i mundshëm", group: "rrjeti" },
  ],
  subsectors: [{ code: "laboratori", name: "Laboratori" }],
  weights: null,
  disclaimer: "Rezultati tregon sinjale rreziku, jo provë korrupsioni.",
};

const ITEM = {
  id: 7,
  key: "SIN-T-000007",
  reference: "SIN-REF-2020-000007",
  title: "Blerje reagentësh",
  announced_on: "2020-03-01",
  procedure: "Procedurë e hapur",
  institution: { id: 3, name: "Spitali Rajonal Testesh" },
  winner: { id: 9, name: "Testfarma SHPK", nipt: "SIN0000009" },
  ceiling: 1000,
  value: 990,
  num_bidders: 1,
  subsector: { code: "laboratori", name: "Laboratori" },
  score: 96.4,
  level: "larte",
  flags: ["single_bidder", "bid_rotation"],
};

let calls: string[] = [];

function mockApi(meta: object = META) {
  calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      calls.push(url);
      let body: unknown = { detail: "?" };
      if (url === "/api/risk/meta") body = meta;
      else if (url.startsWith("/api/institutions")) body = { items: [] };
      else if (url.startsWith("/api/tenders?"))
        body = { total: 1, page: 1, page_size: 25, pages: 1, model_version: "x", items: [ITEM] };
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
}

function renderAt(url: string) {
  const router = createMemoryRouter([{ path: "/tenderet", element: <TendersPage /> }], {
    initialEntries: [url],
  });
  render(
    <QueryClientProvider client={makeQueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return router;
}

afterEach(() => vi.unstubAllGlobals());

describe("Tenderët", () => {
  it("sends the URL filters to the API and links each row to its pages", async () => {
    mockApi();
    renderAt("/tenderet?flag=bid_rotation&level=larte");
    const link = await screen.findByRole("link", { name: "Blerje reagentësh" });
    expect(link).toHaveAttribute("href", "/tenderet/7");
    expect(screen.getByRole("link", { name: "Spitali Rajonal Testesh" })).toHaveAttribute(
      "href",
      "/institucionet/3",
    );
    expect(calls).toContain("/api/tenders?flag=bid_rotation&level=larte&page=1&page_size=25");
    // The export uses the same filters.
    expect(screen.getAllByRole("link", { name: /Eksporto CSV/ })[0]).toHaveAttribute(
      "href",
      "/api/tenders/export.csv?flag=bid_rotation&level=larte",
    );
    // The level comes first in words, the score smaller next to it.
    const row = link.closest("tr")!;
    expect(within(row).getByText("i lartë")).toBeInTheDocument();
    expect(within(row).getByText("96")).toBeInTheDocument();
  });

  it("puts a ticked indicator into the URL and resets the page", async () => {
    mockApi();
    const router = renderAt("/tenderet?page=2");
    await screen.findByRole("link", { name: "Blerje reagentësh" });
    const boxes = screen.getAllByRole("checkbox", { name: "Një ofertues" });
    await userEvent.click(boxes[0]!);
    const sp = new URLSearchParams(router.state.location.search);
    expect(sp.getAll("flag")).toEqual(["single_bidder"]);
    expect(sp.get("page")).toBeNull();
  });
});

describe("Tenderët: model v3 / v2", () => {
  const V3_META = {
    ...META,
    default_model: "v3",
    models: [
      { code: "v3", label: "v3", version: "risk-3.0-test" },
      { code: "v2", label: "v2", version: "risk-2.0-test" },
    ],
  };

  it("shows v3, the app's model, by default, with both models labelled", async () => {
    mockApi(V3_META);
    renderAt("/tenderet");
    await screen.findByRole("link", { name: "Blerje reagentësh" });
    const group = screen.getByRole("group", { name: "Modeli i rrezikut që rendit listën" });
    const v3 = within(group).getByRole("radio", { name: /Modeli v3 · modeli i aplikacionit/ });
    const v2 = within(group).getByRole("radio", { name: /Modeli v2 · modeli i mëparshëm/ });
    expect(v3).toBeChecked();
    expect(v2).not.toBeChecked();
    expect(screen.queryByText(/modelit të mëparshëm, v2/)).toBeNull();
    expect(calls).toContain("/api/tenders?page=1&page_size=25");
  });

  it("switches the list and the CSV export to v2 through the URL, not as a filter", async () => {
    mockApi(V3_META);
    const router = renderAt("/tenderet?flag=single_bidder&page=3");
    await screen.findByRole("link", { name: "Blerje reagentësh" });
    await userEvent.click(screen.getByRole("radio", { name: /Modeli v2/ }));
    const sp = new URLSearchParams(router.state.location.search);
    expect(sp.get("model")).toBe("v2");
    expect(sp.get("page")).toBeNull();
    expect(sp.getAll("flag")).toEqual(["single_bidder"]);
    expect(await screen.findByText(/modelit të mëparshëm, v2/)).toBeInTheDocument();
    expect(calls).toContain("/api/tenders?model=v2&flag=single_bidder&page=1&page_size=25");
    expect(screen.getAllByRole("link", { name: /Eksporto CSV/ })[0]).toHaveAttribute(
      "href",
      "/api/tenders/export.csv?model=v2&flag=single_bidder",
    );
    // One filter is active (the indicator); the model is not counted as one.
    expect(screen.getByRole("button", { name: "pastro filtrat (1)" })).toBeInTheDocument();
    // Back to v3 removes the parameter.
    await userEvent.click(screen.getByRole("radio", { name: /Modeli v3/ }));
    expect(new URLSearchParams(router.state.location.search).get("model")).toBeNull();
  });

  it("falls back to v2 when v3 has not been computed, and v3 cannot be chosen", async () => {
    mockApi({ ...META, default_model: "v2", models: [{ code: "v2", label: "v2", version: "risk-2.0-test" }] });
    renderAt("/tenderet");
    await screen.findByRole("link", { name: "Blerje reagentësh" });
    expect(screen.getByRole("radio", { name: /Modeli v3/ })).toBeDisabled();
    expect(screen.getByRole("radio", { name: /Modeli v2/ })).toBeChecked();
  });
});

describe("RiskLevel", () => {
  it("shows a dash without a score", () => {
    render(<RiskLevel level={null} score={null} />);
    expect(screen.getByText("—")).toBeInTheDocument();
  });

  it("shows the level large on the tender page", () => {
    render(<RiskLevel level="mesem" score={74.6} size="lg" />);
    expect(screen.getByText("Rrezik i mesëm")).toBeInTheDocument();
    expect(screen.getByText("75 / 100")).toBeInTheDocument();
  });
});

describe("Tenderët on a phone", () => {
  it("shows cards instead of a sideways-scrolling table", async () => {
    vi.stubGlobal("matchMedia", (q: string) => ({
      matches: !q.includes("min-width"),
      addEventListener: () => {},
      removeEventListener: () => {},
    }));
    mockApi();
    renderAt("/tenderet");
    const link = await screen.findByRole("link", { name: "Blerje reagentësh" });
    expect(document.querySelector("table")).toBeNull();
    const card = link.closest("li")!;
    expect(within(card).getByText("i lartë")).toBeInTheDocument();
    expect(within(card).getByText(/Spitali Rajonal Testesh/)).toBeInTheDocument();
  });
});
