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
  tour_seen_at: "2026-01-02T10:00:00Z",
};

const flag = (code: string, label: string, triggered: boolean, evidence: string | null = null) => ({
  code,
  label,
  group: "tender",
  triggered,
  strength: triggered ? 1 : 0,
  weight: 0.3,
  observed: code === "short_deadline" ? 2 : null,
  threshold: null,
  evidence,
});

const detail = {
  tender: {
    id: 7,
    key: "SIN-T-000007",
    reference: null,
    title: "Blerje karburanti",
    status: "Fitues i shpallur",
    procedure: "Procedurë e hapur",
    contract_type: "Mallra",
    announced_on: "2014-09-09",
    submission_deadline: "2014-09-11T10:00:00Z",
    awarded_on: null,
    ceiling: 1000,
    value: 997,
    bid_ratio: 0.997,
    num_bidders: 1,
    cpv_code: null,
    institution: { id: 1, name: "Spitali Rajonal Testesh", city: null },
    winner: { id: 2, name: "Testa SHPK", nipt: "SIN0000002" },
  },
  bids: [{ company: { id: 2, name: "Testa SHPK", nipt: "SIN0000002" }, value: 997, rank: 1, is_winner: true, is_disqualified: false }],
  appeals: [],
  risk: {
    model_version: "risk-2.0-test",
    score: 98,
    level: "larte",
    rule_component: 0.5,
    anomaly_component: 0.5,
    reasons: [
      { kind: "flag", code: "single_bidder", label: "Vetëm një ofertues", display: null, contribution: 0.3 },
      { kind: "feature", code: "log_deadline_days", label: "Afati i ofertimit", display: "2 ditë", contribution: 0.1 },
    ],
  },
  flags: [
    flag("single_bidder", "Vetëm një ofertues", true, "1 ofertë e paraqitur."),
    flag("high_bid_ratio", "Oferta shumë afër fondit limit", true, "Oferta fituese është 99,7% e fondit limit."),
    flag("short_deadline", "Afat shumë i shkurtër për ofertim", false),
  ],
  network: null,
  subsector: { rules: { code: "tjeter", name: "Tjetër" }, classifier: null, agree: null },
  document: { available: false, analyses: 0 },
  disclaimer: "Rezultati tregon sinjale rreziku, jo provë korrupsioni.",
};

const explanation = {
  tender: { id: 7, key: "SIN-T-000007" },
  mode: "llm",
  provider: "gemini",
  llm_model: "gemini-test",
  paragraphs: ["Spitalin e shërbeu një ofertues i vetëm.", "Rezultati tregon sinjale rreziku, jo provë korrupsioni."],
  fallback_reason: null,
  cached: false,
  disclaimer: "Rezultati tregon sinjale rreziku, jo provë korrupsioni.",
};

function setup(tender: typeof detail = detail, expl: object = explanation) {
  const calls: string[] = [];
  const handlers: Record<string, unknown> = {
    "/api/auth/me": user,
    "/api/tenders/7": tender,
    "/api/tenders/7/explanation": expl,
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      calls.push(url);
      const body = handlers[url];
      return new Response(JSON.stringify(body ?? { detail: "x" }), {
        status: body ? 200 : 404,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  const router = createMemoryRouter(routes, { initialEntries: ["/tenderet/7"] });
  render(
    <QueryClientProvider client={makeQueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

describe("tender page", () => {
  it("tells the story: verdict, reasons, evidence, document, then Ma shpjego", async () => {
    const calls = setup();
    expect(await screen.findByRole("heading", { level: 1, name: "Blerje karburanti" })).toBeInTheDocument();

    // The verdict comes first, with words and the meter, then one plain sentence.
    expect(screen.getByText("Rrezik i lartë")).toBeInTheDocument();
    expect(screen.getByText(/Ndër 10% më të rrezikshmit/)).toBeInTheDocument();
    expect(screen.getByText(/Spitali Rajonal Testesh bleu nga Testa SHPK/)).toBeInTheDocument();
    expect(screen.getByText("e vetmja ofertuese").tagName).toBe("MARK");

    // Sections in story order.
    const order = ["Pse?", "Provat", "Dokumenti", "Ma shpjego"].map((name) =>
      screen.getByRole("heading", { name }),
    );
    for (let i = 1; i < order.length; i++)
      expect(order[i - 1]!.compareDocumentPosition(order[i]!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

    // Evidence of the fired indicators; the quiet one is folded away.
    const provat = screen.getByRole("region", { name: "Provat" });
    expect(within(provat).getByText("Oferta fituese është 99,7% e fondit limit.")).toBeInTheDocument();

    // "Ma shpjego" calls the API only when asked, then shows the text.
    expect(calls).not.toContain("/api/tenders/7/explanation");
    await userEvent.click(screen.getByRole("button", { name: "Ma shpjego" }));
    expect(await screen.findByText("Spitalin e shërbeu një ofertues i vetëm.")).toBeInTheDocument();
    expect(calls).toContain("/api/tenders/7/explanation");
  });

  it("names why the template was used in Albanian, from the code the API sends", async () => {
    setup(detail, {
      ...explanation,
      mode: "template",
      provider: undefined,
      llm_model: undefined,
      fallback_reason: "guard_rejected",
    });
    await userEvent.click(await screen.findByRole("button", { name: "Ma shpjego" }));
    expect(
      await screen.findByText(/U përdor shablloni: teksti i modelit përmendte një numër ose emër/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/guard_rejected/)).not.toBeInTheDocument();
  });

  it("rounds the bid ratio once, so the lede agrees with the evidence", async () => {
    // 1 688 000 / 1 692 300 = 0.99746: 99,7%, not 99,8% (which 0.9975 would give).
    setup({ ...detail, tender: { ...detail.tender, value: 1688000, ceiling: 1692300, bid_ratio: 1688000 / 1692300 } });
    expect(await screen.findByText("99,7% e fondit limit")).toBeInTheDocument();
    expect(screen.queryByText(/99,8%/)).not.toBeInTheDocument();
  });

  it("says what the level is relative to: the whole list for v3, the subsector for v2", async () => {
    setup({ ...detail, model: "v3" } as typeof detail);
    expect(await screen.findByText(/Ndër 10% më të rrezikshmit të të gjithë tenderëve/)).toBeInTheDocument();
  });

  it("offers the dossier as a PDF made on the server, without fetching it first", async () => {
    const calls = setup();
    const link = await screen.findByRole("link", { name: "Shkarko dosjen (PDF)" });
    expect(link).toHaveAttribute("href", "/api/tenders/7/dossier.pdf");
    expect(link).toHaveAttribute("download");
    expect(calls).not.toContain("/api/tenders/7/dossier.pdf");
    // It sits in the header, before the story starts.
    const pse = screen.getByRole("heading", { name: "Pse?" });
    expect(link.compareDocumentPosition(pse) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});
