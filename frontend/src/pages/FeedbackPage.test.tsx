import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import type { Role, User } from "../lib/api";
import { makeQueryClient, routes } from "../routes";

const person = (role: Role): User => ({
  id: 1,
  username: "ana",
  display_name: "Ana",
  role,
  is_active: true,
  must_change_password: false,
  created_at: "2026-01-01T10:00:00Z",
  last_login_at: null,
  tour_seen_at: "2026-01-02T10:00:00Z",
});

const detail = {
  tender: {
    id: 7,
    key: "SIN-T-000007",
    reference: null,
    title: "Blerje karburanti",
    status: null,
    procedure: null,
    contract_type: null,
    announced_on: "2014-09-09",
    submission_deadline: null,
    awarded_on: null,
    ceiling: 1000,
    value: 997,
    bid_ratio: 0.997,
    num_bidders: 1,
    cpv_code: null,
    institution: null,
    winner: null,
  },
  bids: [],
  appeals: [],
  risk: {
    model_version: "risk-2.0-test",
    score: 91,
    level: "larte",
    rule_component: 0.5,
    anomaly_component: 0.5,
    reasons: [],
  },
  flags: [],
  network: null,
  subsector: { rules: { code: "tjeter", name: "Tjetër" }, classifier: null, agree: null },
  document: { available: false, analyses: 0 },
  disclaimer: "Rezultati tregon sinjale rreziku, jo provë korrupsioni.",
};

const NOTICE = "Vlerësimet mblidhen vetëm për një model të ardhshëm. Ato nuk e ndryshojnë rezultatin e modelit v2.";
const other = {
  user: { id: 2, name: "Beni" },
  label: "false_alarm",
  note: "Afati ishte i arsyeshëm.",
  model_version: "risk-2.0-test",
  score_at_label: 91,
  created_at: "2026-11-30T10:00:00Z",
  updated_at: "2026-11-30T10:00:00Z",
};
const labels = { tender_id: 7, mine: null, others: [other], note_max: 280, notice: NOTICE };

const reviewItem = {
  id: 9,
  key: "SIN-T-000009",
  reference: null,
  title: "Reagentë laboratori",
  announced_on: "2015-01-01",
  procedure: null,
  institution: { id: 1, name: "Spitali Rajonal Testesh" },
  winner: null,
  ceiling: null,
  value: null,
  num_bidders: 2,
  subsector: { code: "laboratori", name: "Laboratori" },
  score: 89.8,
  level: "mesem",
  flags: ["single_bidder"],
  distance: 0.2,
  side: "nen",
  n_labels: 1,
};

const counts = (labelled: number, confirmed: number, false_alarm: number, unclear: number) => ({
  labelled,
  confirmed,
  false_alarm,
  unclear,
});

const summary = {
  model_version: "risk-2.0-test",
  notice: NOTICE,
  totals: {
    labels: 25,
    tenders: 13,
    labelers: 3,
    by_label: { confirmed: 12, false_alarm: 9, unclear: 4 },
    by_consensus: { confirmed: 5, false_alarm: 4, unclear: 4 },
    scored_tenders: 4388,
  },
  labelers: [
    { id: 1, name: "Ana", labels: 12 },
    { id: 2, name: "Beni", labels: 12 },
  ],
  by_level: [
    { code: "larte", label: "i lartë", ...counts(10, 5, 3, 2) },
    { code: "mesem", label: "i mesëm", ...counts(2, 0, 0, 2) },
    { code: "ulet", label: "i ulët", ...counts(1, 0, 1, 0) },
  ],
  top: [{ k: 50, ...counts(12, 8, 3, 1) }],
  separation: { auc: 0.83, n_confirmed: 5, n_false_alarm: 4, mean_confirmed: 97, mean_false_alarm: 72 },
  agreement: {
    tenders_multi: 12,
    kappa: 0.7,
    words: "pajtim i mirë",
    method: "cohen",
    pairs: [
      {
        a: { id: 1, name: "Ana" },
        b: { id: 2, name: "Beni" },
        n: 12,
        observed: 0.833,
        kappa: 0.7,
        words: "pajtim i mirë",
        few: false,
      },
    ],
  },
};

interface Call {
  url: string;
  method: string;
  body: unknown;
}

function setup(role: Role, path: string, sum: unknown = summary) {
  const calls: Call[] = [];
  let mine: unknown = null;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      const body = init?.body ? JSON.parse(init.body as string) : undefined;
      calls.push({ url, method, body });
      let out: unknown = null;
      if (url === "/api/auth/me") out = person(role);
      else if (url === "/api/tenders/7") out = detail;
      else if (url === "/api/tenders/7/labels") {
        if (method === "POST")
          mine = {
            ...other,
            user: { id: 1, name: "Ana" },
            ...(body as object),
            updated_at: "2026-12-01T09:00:00Z",
          };
        out = { ...labels, mine };
      } else if (url.startsWith("/api/feedback/next")) out = { model_version: "x", threshold: 90, items: [reviewItem] };
      else if (url === "/api/feedback/summary") out = sum;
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
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

describe("analyst feedback on the tender page", () => {
  it("is not shown to viewers, who never load a label or a note", async () => {
    const calls = setup("viewer", "/tenderet/7");
    expect(await screen.findByRole("heading", { level: 1, name: "Blerje karburanti" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Vlerësimi i analistit" })).toBeNull();
    expect(screen.queryByText(/Vlerësojeni/)).toBeNull();
    expect(screen.queryByText("Afati ishte i arsyeshëm.", { exact: false })).toBeNull();
    expect(calls.some((c) => c.url.includes("/labels") || c.url.startsWith("/api/feedback"))).toBe(false);
    expect(screen.queryAllByRole("link", { name: "Vlerësimet" })).toHaveLength(0);
  });

  it("lets an analyst label a tender with a short note, then suggests the next one", async () => {
    const calls = setup("analyst", "/tenderet/7");
    const section = await screen.findByRole("region", { name: "Vlerësimi i analistit" });
    // The other analyst's label and note are there for analysts.
    expect(await within(section).findByText("«Afati ishte i arsyeshëm.»")).toBeInTheDocument();
    expect(within(section).getByText(NOTICE, { exact: false })).toBeInTheDocument();

    const save = within(section).getByRole("button", { name: "Ruaj vlerësimin" });
    expect(save).toBeDisabled();
    await userEvent.click(within(section).getByRole("radio", { name: "E konfirmuar si e dyshimtë" }));
    const note = within(section).getByRole("textbox", { name: "Shënim (pa detyrim)" });
    expect(note).toHaveAttribute("maxLength", "280");
    await userEvent.type(note, "Afat 2 ditë");
    expect(within(section).getByText("11 / 280")).toBeInTheDocument();
    await userEvent.click(save);

    const posted = calls.find((c) => c.method === "POST");
    expect(posted).toMatchObject({
      url: "/api/tenders/7/labels",
      body: { label: "confirmed", note: "Afat 2 ditë" },
    });
    expect(await within(section).findByText(/U ruajt/)).toBeInTheDocument();
    expect(within(section).getByRole("button", { name: "Tërhiq vlerësimin" })).toBeInTheDocument();
    expect(await within(section).findByRole("link", { name: /Tenderi tjetër për shqyrtim/ })).toHaveAttribute(
      "href",
      "/tenderet/9",
    );
    // Analysts get the page in the menu.
    expect(screen.getAllByRole("link", { name: "Vlerësimet" }).length).toBeGreaterThan(0);
  });
});

describe("Vlerësimet page", () => {
  it("is closed to viewers", async () => {
    const calls = setup("viewer", "/vleresimet");
    expect(await screen.findByText("Kjo faqe është vetëm për analistët dhe administratorët.")).toBeInTheDocument();
    expect(calls.some((c) => c.url.startsWith("/api/feedback"))).toBe(false);
  });

  it("shows counts, the review queue with its one-sentence reason, the model comparison and kappa", async () => {
    setup("admin", "/vleresimet");
    expect(await screen.findByRole("heading", { level: 1, name: "Vlerësimet" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Eksporto CSV" })).toHaveAttribute("href", "/api/feedback/export.csv");
    expect(await screen.findByText(NOTICE)).toBeInTheDocument();

    const queue = screen.getByRole("region", { name: "Shqyrto më pas" });
    expect(within(queue).getByText(/ku modeli është më pak i sigurt/)).toBeInTheDocument();
    expect(await within(queue).findByRole("link", { name: "Reagentë laboratori" })).toHaveAttribute("href", "/tenderet/9");
    expect(within(queue).getByText(/0,2 nën pragun/)).toBeInTheDocument();

    const model = screen.getByRole("region", { name: "Analistët dhe modeli" });
    expect(
      within(model).getByText(/Nga 50 tenderët me rezultatin më të lartë, analistët kanë vlerësuar 12/),
    ).toBeInTheDocument();
    expect(within(model).getByText(/jo saktësinë e modelit/)).toBeInTheDocument();

    const agreement = screen.getByRole("region", { name: "Pajtimi mes analistëve" });
    expect(within(agreement).getByText("Ana dhe Beni")).toBeInTheDocument();
    expect(within(agreement).getAllByText("pajtim i mirë").length).toBeGreaterThan(0);
  });

  it("with no labels yet, shows one calm empty state and a way to the first tender, not a row of zeros", async () => {
    const empty = {
      ...summary,
      totals: { ...summary.totals, labels: 0, tenders: 0, labelers: 0, by_label: { confirmed: 0, false_alarm: 0, unclear: 0 } },
      labelers: [],
    };
    setup("admin", "/vleresimet", empty);
    expect(await screen.findByText("Ende pa vlerësime")).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "Shqyrto tenderin e parë" })).toHaveAttribute(
      "href",
      "/tenderet/9#vleresimi",
    );
    expect(screen.queryByLabelText("Numrat e vlerësimeve")).toBeNull();
    expect(screen.queryByRole("region", { name: "Analistët dhe modeli" })).toBeNull();
    expect(screen.getByRole("region", { name: "Shqyrto më pas" })).toBeInTheDocument();
  });
});
