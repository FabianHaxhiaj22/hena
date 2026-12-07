import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import { makeQueryClient, routes } from "./routes";
import type { User } from "./lib/api";

const admin: User = {
  id: 1,
  username: "admin",
  display_name: "Administrator",
  role: "admin",
  is_active: true,
  must_change_password: false,
  created_at: "2026-01-01T10:00:00Z",
  last_login_at: null,
};

type Handler = (init?: RequestInit) => { status: number; body: unknown };

function mockApi(handlers: Record<string, Handler>) {
  const calls: { key: string; init?: RequestInit }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const key = `${init?.method ?? "GET"} ${url}`;
      calls.push({ key, init });
      const h = handlers[key];
      const { status, body } = h ? h(init) : { status: 404, body: { detail: "x" } };
      return new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  return calls;
}

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(
    <QueryClientProvider client={makeQueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
  return router;
}

afterEach(() => vi.unstubAllGlobals());

describe("app shell", () => {
  it("keeps the top bar short: the less-used pages are under Më shumë", async () => {
    const user = userEvent.setup();
    mockApi({
      "GET /api/auth/me": () => ({ status: 200, body: { ...admin, tour_seen_at: "2026-01-02T10:00:00Z" } }),
    });
    renderAt("/rreth-nesh");
    const nav = await screen.findByRole("navigation", { name: "Navigimi kryesor" });
    const more = within(nav).getByRole("button", { name: /Më shumë/ });
    expect(more).toHaveAttribute("aria-expanded", "false");
    await user.click(more);
    expect(more).toHaveAttribute("aria-expanded", "true");
    const list = document.getElementById("nav-more")!;
    expect(within(list).getAllByRole("link").map((a) => a.getAttribute("href"))).toEqual([
      "/metodologjia",
      "/rreth-nesh",
    ]);
    await user.keyboard("{Escape}");
    expect(more).toHaveAttribute("aria-expanded", "false");
    // A short label in the bar keeps the page's full name.
    expect(within(nav).getByRole("link", { name: "Eksploro modelin" })).toHaveAttribute("href", "/eksploro");
  });

  it("sends anonymous visitors to the login page", async () => {
    mockApi({ "GET /api/auth/me": () => ({ status: 401, body: { detail: "x" } }) });
    const router = renderAt("/");
    expect(await screen.findByRole("heading", { name: "Hyr në llogari" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/hyr");
  });

  it("forces a password change on first login", async () => {
    mockApi({
      "GET /api/auth/me": () => ({ status: 200, body: { ...admin, must_change_password: true } }),
    });
    const router = renderAt("/");
    expect(await screen.findByText("Vendosni fjalëkalimin tuaj")).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/ndrysho-fjalekalimin");
  });

  const item = (id: number, title: string) => ({
    id,
    key: `SIN-T-00000${id}`,
    reference: null,
    title,
    announced_on: "2014-09-09",
    procedure: "Procedurë e hapur",
    institution: { id: 1, name: "Spitali Rajonal Testesh" },
    winner: { id: 2, name: "Testa SHPK", nipt: "SIN0000002" },
    ceiling: 1000,
    value: 990,
    num_bidders: 1,
    subsector: { code: "tjeter", name: "Tjetër" },
    score: 100,
    level: "larte",
    flags: ["single_bidder", "high_bid_ratio"],
  });
  const dashboard = {
    model_version: "risk-2.0-test",
    scored: 4414,
    with_flag: 2900,
    levels: { larte: 441, mesem: 883, ulet: 3090 },
    flags: [{ code: "single_bidder", label: "Vetëm një ofertues", count: 1190, share: 0.27 }],
    by_year: [{ year: 2014, tenders: 549, value: 1, avg_score: 50, single_bid_share: 0.3, high: 65 }],
    subsectors: [],
    top_tenders: [1, 2, 3, 4, 5, 6].map((i) => item(i, `Blerje ${i}`)),
    top_institutions: [],
  };

  it("welcomes first: one sentence, three ways in, the five riskiest tenders, then numbers", async () => {
    mockApi({
      "GET /api/auth/me": () => ({ status: 200, body: admin }),
      "GET /api/stats/dashboard": () => ({ status: 200, body: dashboard }),
    });
    const user = userEvent.setup();
    const router = renderAt("/");
    expect(
      await screen.findByRole("heading", { level: 1, name: "Cilët tenderë duhen parë më nga afër?" }),
    ).toBeInTheDocument();
    expect(await screen.findByText(/Hëna lexon 4\s414 tenderë të shëndetësisë/)).toBeInTheDocument();

    const entries = screen.getByRole("navigation", { name: "Ku të filloni" });
    for (const [name, href] of [
      ["Kërko tenderë", "/tenderet"],
      ["Institucionet", "/institucionet"],
      ["Rrjeti", "/rrjeti"],
    ])
      expect(within(entries).getByRole("link", { name })).toHaveAttribute("href", href);

    // Exactly five cards, in rank order, each linking to its tender.
    const cards = screen.getAllByRole("article");
    expect(cards).toHaveLength(5);
    expect(within(cards[0]!).getByRole("link", { name: "Blerje 1" })).toHaveAttribute("href", "/tenderet/1");
    expect(within(cards[0]!).getByText("Një ofertues")).toBeInTheDocument();
    expect(screen.queryByText("Blerje 6")).not.toBeInTheDocument();

    // Numbers come second; the plan and "Ma shpjego" are no longer on the home page.
    expect(screen.getByRole("heading", { name: "Në shifra" })).toBeInTheDocument();
    expect(screen.queryByText("Plani i zhvillimit")).not.toBeInTheDocument();
    expect(screen.queryByText("Ma shpjego")).not.toBeInTheDocument();

    // One synthetic-data notice, in the footer.
    const notices = screen.getAllByText(
      "Të dhëna sintetike, të modeluara sipas statistikave reale të prokurimeve.",
    );
    expect(notices).toHaveLength(1);
    expect(notices[0]!.closest("footer")).not.toBeNull();
    expect(notices[0]!.closest("a")).toHaveAttribute("href", "/metodologjia");
    expect(document.querySelector("[data-origin]")).toBeNull();
    expect(document.body.textContent).not.toMatch(/korrupsion(?!i\.)/i);

    // The search box opens the tender search with the words in the URL.
    await user.type(screen.getByRole("textbox", { name: "Kërko tenderë" }), "reagent");
    await user.click(screen.getByRole("button", { name: "Kërko" }));
    expect(router.state.location.pathname).toBe("/tenderet");
    expect(router.state.location.search).toBe("?q=reagent");
  });

  it("explains the data and credits the sources on the methodology page", async () => {
    mockApi({ "GET /api/auth/me": () => ({ status: 200, body: admin }) });
    renderAt("/metodologjia");
    expect(await screen.findByRole("heading", { name: "Metodologjia" })).toBeInTheDocument();
    expect(screen.getByText(/Të gjitha të dhënat në Hëna janë sintetike/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "doi:10.17632/nfhtfwn5nk.2" })).toHaveAttribute(
      "href",
      "https://doi.org/10.17632/nfhtfwn5nk.2",
    );
    // The sources sit side by side, each with its title, licence and link.
    const sources = within(screen.getByRole("list", { name: "Burimet" })).getAllByRole("listitem");
    expect(sources).toHaveLength(3);
    const [calibration, appeals, own] = sources as [HTMLElement, HTMLElement, HTMLElement];
    expect(within(calibration).getByRole("link", { name: "CC BY-NC-SA 4.0" })).toBeInTheDocument();
    expect(within(appeals).getByText("Komisioni i Prokurimit Publik")).toBeInTheDocument();
    expect(within(appeals).getByRole("link", { name: "CC BY 4.0" })).toBeInTheDocument();
    expect(within(appeals).getByRole("link", { name: "publikimi 134" })).toHaveAttribute(
      "href",
      "https://data.open-contracting.org/en/publication/134",
    );
    expect(within(own).getByRole("link", { name: "CC BY-NC-SA 4.0" })).toBeInTheDocument();
    expect(within(own).getByRole("link", { name: "Tenderët dhe eksporti" })).toHaveAttribute("href", "/tenderet");
  });

  it("hides the users page from non-admins", async () => {
    mockApi({ "GET /api/auth/me": () => ({ status: 200, body: { ...admin, role: "viewer" } }) });
    renderAt("/admin/perdoruesit");
    expect(await screen.findByText("Nuk keni leje")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Përdoruesit" })).not.toBeInTheDocument();
  });
});

describe("admin user management", () => {
  it("creates a user and shows the generated password once", async () => {
    const created: User = { ...admin, id: 2, username: "ana", display_name: null, role: "analyst" };
    let users = [admin];
    const calls = mockApi({
      "GET /api/auth/me": () => ({ status: 200, body: admin }),
      "GET /api/users": () => ({ status: 200, body: users }),
      "POST /api/users": () => {
        users = [admin, created];
        return {
          status: 201,
          body: { user: created, username: "ana", password: "Abcd-Efgh-Jkmn-Pqrs" },
        };
      },
    });
    const user = userEvent.setup();
    renderAt("/admin/perdoruesit");

    await user.type(await screen.findByLabelText("Emri i përdoruesit"), "ana");
    await user.selectOptions(screen.getByLabelText("Roli"), "analyst");
    await user.click(screen.getByRole("button", { name: /Krijo llogarinë/ }));

    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByTestId("cred-password")).toHaveTextContent("Abcd-Efgh-Jkmn-Pqrs");
    expect(within(dialog).getByText(/shfaqen vetëm një herë/)).toBeInTheDocument();

    const post = calls.find((c) => c.key === "POST /api/users");
    expect(JSON.parse(String(post?.init?.body))).toEqual({
      username: "ana",
      display_name: null,
      role: "analyst",
    });
    expect(new Headers(post?.init?.headers).get("X-Hena-Request")).toBe("1");

    // Must acknowledge before closing; afterwards the password is gone from the page.
    const close = within(dialog).getByRole("button", { name: "Mbyll" });
    expect(close).toBeDisabled();
    await user.click(within(dialog).getByRole("checkbox"));
    await user.click(close);
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(document.body.textContent).not.toContain("Abcd-Efgh-Jkmn-Pqrs");
    expect(await screen.findByText("@ana · Hyrja e fundit: —")).toBeInTheDocument();
  });

  it("refuses email addresses as usernames", async () => {
    mockApi({
      "GET /api/auth/me": () => ({ status: 200, body: admin }),
      "GET /api/users": () => ({ status: 200, body: [admin] }),
    });
    const user = userEvent.setup();
    renderAt("/admin/perdoruesit");
    await user.type(await screen.findByLabelText("Emri i përdoruesit"), "ana" + "@" + "x.al");
    expect(screen.getByText(/Mos përdorni adresë emaili/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Krijo llogarinë/ })).toBeDisabled();
  });
});

describe("network page", () => {
  const summary = {
    computed: true,
    model_version: "graph-1.0-test",
    stats: {
      institutions: 2,
      companies_in_graph: 3,
      companies_total: 4,
      edges: 4,
      communities: 2,
      largest_community: 3,
      modularity: 0.31,
      candidate_pairs: 1,
      flagged_pairs: 0,
      rotation_tenders: 0,
      owner_links: 0,
    },
    config: {
      rotation: {
        min_wins_each: 2,
        max_contested_bids: 0,
        min_alternation: 0.5,
        max_p_chance: 0.25,
      },
      top_k: 3,
    },
    owner_data: {
      available: false,
      links: 0,
      note: "Të dhënat sintetike nuk kanë informacion për pronarët e kompanive.",
    },
  };
  const node = (id: string, name: string, community: number, x: number, y: number) => ({
    id,
    kind: id.startsWith("i:") ? "institution" : "company",
    entity_id: Number(id.slice(2)),
    name,
    community,
    x,
    y,
    wins: 3,
    value: 1000,
    rotation_pairs: 0,
  });
  const graph = {
    model_version: "graph-1.0-test",
    nodes: [
      node("i:1", "Spitali Rajonal Verintina", 0, 0.1, 0.1),
      node("c:10", "Floraquisara Farma SHPK", 0, 0.2, 0.15),
      node("c:11", "Mirelvento Med SHPK", 0, 0.15, 0.3),
      node("i:2", "Qendra Shëndetësore Tavoreni", 1, 0.8, 0.8),
      node("c:12", "Zantoruma Lab SHPK", 1, 0.9, 0.7),
    ],
    edges: [
      { source: "i:1", target: "c:10", wins: 2, value: 600 },
      { source: "i:1", target: "c:11", wins: 1, value: 400 },
      { source: "i:2", target: "c:12", wins: 3, value: 900 },
      { source: "i:2", target: "c:10", wins: 1, value: 100 },
    ],
    communities: [
      { id: 0, size: 3, institutions: 1, companies: 2, internal_wins: 3, internal_value: 1000, share_of_wins: 0.43, rotation_pairs: 0 },
      { id: 1, size: 2, institutions: 1, companies: 1, internal_wins: 3, internal_value: 900, share_of_wins: 0.43, rotation_pairs: 0 },
    ],
    owner_data: summary.owner_data,
  };
  const candidate = {
    id: 5,
    company_a: { id: 10, name: "Floraquisara Farma SHPK" },
    company_b: { id: 11, name: "Mirelvento Med SHPK" },
    institution: { id: 1, name: "Spitali Rajonal Verintina" },
    subsector: { code: "laboratori", name: "Laboratori" },
    cell_tenders: 6,
    wins_a: 2,
    wins_b: 2,
    bids_a: 3,
    bids_b: 2,
    co_bids_cell: 2,
    co_bids_market: 2,
    contested_bids: 2,
    cover_bids: 0,
    alternation: 1,
    p_no_meeting: 0.4,
    p_chance: 0.4,
    joint_share: 0.67,
    score: 0.6,
    flagged: false,
  };
  const company = {
    kind: "company",
    id: 10,
    name: "Floraquisara Farma SHPK",
    nipt: "SIN0000010",
    signals: {
      community: 0,
      n_buyers: 2,
      wins: 3,
      bids: 5,
      win_rate: 0.6,
      total_value: 700,
      top_buyer_share: 0.6,
      n_co_bidders: 4,
      rotation_pairs: 0,
      max_rotation_score: null,
    },
    buyers: [{ id: 1, name: "Spitali Rajonal Verintina", wins: 2, value: 600, share: 0.6 }],
    rotation: [],
    owner_data: summary.owner_data,
  };

  function networkApi(extra: Record<string, Handler> = {}) {
    return mockApi({
      "GET /api/auth/me": () => ({ status: 200, body: admin }),
      "GET /api/network/summary": () => ({ status: 200, body: summary }),
      "GET /api/network/graph": () => ({ status: 200, body: graph }),
      "GET /api/network/rotation?flagged_only=true&limit=50": () => ({ status: 200, body: [] }),
      "GET /api/network/rotation?flagged_only=false&limit=8": () => ({
        status: 200,
        body: [candidate],
      }),
      "GET /api/network/concentration?limit=10": () => ({ status: 200, body: [] }),
      "GET /api/network/companies/10": () => ({ status: 200, body: company }),
      // The app on v2: graph 1.2's pairs apply.
      "GET /api/network/rotation-groups": () => ({
        status: 200,
        body: { model: "v2", model_version: "risk-2.0-test", method: "graph-1.2", groups: [] },
      }),
      ...extra,
    });
  }

  it("draws the network, highlights a cluster and shows a node's details on click", async () => {
    const calls = networkApi();
    const user = userEvent.setup();
    renderAt("/rrjeti");
    expect(await screen.findByRole("heading", { name: "Rrjeti" })).toBeInTheDocument();
    expect(screen.getByText("Pa të dhëna për pronarët")).toBeInTheDocument();
    expect(screen.getAllByText(/Rezultati tregon sinjale rreziku, jo provë korrupsioni/).length).toBeGreaterThan(0);

    const node = await screen.findByRole("button", { name: "Kompani: Floraquisara Farma SHPK" });
    expect(screen.getByRole("button", { name: "Institucion: Spitali Rajonal Verintina" })).toBeInTheDocument();

    // Highlight a cluster.
    const chip = screen.getByRole("button", { name: /Grupi 2/ });
    await user.click(chip);
    expect(chip).toHaveAttribute("aria-pressed", "true");
    const zantoruma = screen.getByRole("button", { name: "Kompani: Zantoruma Lab SHPK" });
    expect(zantoruma).toHaveAttribute("fill-opacity", "0.95");
    expect(node).toHaveAttribute("fill-opacity", "0.15");

    // Click a node: its details load, and the cluster filter is released.
    await user.click(node);
    expect(await screen.findByRole("heading", { name: "Floraquisara Farma SHPK" })).toBeInTheDocument();
    expect(calls.some((c) => c.key === "GET /api/network/companies/10")).toBe(true);
    expect(screen.getByText(/NIPT SIN0000010/)).toBeInTheDocument();
    expect(screen.getByText("nuk ka të dhëna.")).toBeInTheDocument();
    expect(node).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Të gjitha" })).toHaveAttribute("aria-pressed", "true");
  });

  it("explains why no rotation pair is flagged", async () => {
    networkApi();
    renderAt("/rrjeti");
    expect(
      await screen.findByText("Asnjë çift nuk i plotëson të gjitha kriteret"),
    ).toBeInTheDocument();
    expect(await screen.findByText(/konkurrojnë vërtet me njëra-tjetrën te ky institucion \(2 tenderë/)).toBeInTheDocument();
    expect(screen.getByText(/mund të jetë rastësi/)).toBeInTheDocument();
  });

  it("with v3, shows graph 1.3's rotation groups, rings their members and lists them per node", async () => {
    const group = {
      id: "1-tjeter-10-12",
      institution: { id: 1, name: "Spitali Rajonal Verintina" },
      subsector: { code: "tjeter", name: "Tjetër" },
      members: [
        { id: 10, name: "Floraquisara Farma SHPK", turns: 4 },
        { id: 12, name: "Zantoruma Lab SHPK", turns: 3 },
      ],
      changes: 6,
      alternation: 0.86,
      group_share: 0.9,
      cover_bids: 2,
      cell_tenders: 9,
      p_turns: 0.01,
      p_adjusted: 0.0042,
      strength: 0.8,
      tenders: [{ id: 5, key: "SIN-T-000005" }],
    };
    const calls = networkApi({
      "GET /api/network/rotation-groups": () => ({
        status: 200,
        body: { model: "v3", model_version: "risk-3.0-test", method: "graph-1.3", groups: [group] },
      }),
      "GET /api/network/companies/10": () => ({ status: 200, body: { ...company, rotation_groups: [group] } }),
    });
    const user = userEvent.setup();
    renderAt("/rrjeti");
    expect(await screen.findByText("Grupe me rotacion të mundshëm")).toBeInTheDocument();
    expect((await screen.findAllByText("4 + 3")).length).toBeGreaterThan(0);
    expect(screen.queryByText("Asnjë çift nuk i plotëson të gjitha kriteret")).toBeNull();
    expect(calls.some((c) => c.key.includes("flagged_only"))).toBe(false);
    await user.click(await screen.findByRole("button", { name: "Kompani: Floraquisara Farma SHPK" }));
    expect(await screen.findByRole("button", { name: "me Zantoruma Lab SHPK" })).toBeInTheDocument();
  });

  it("draws shared-owner links and lists sister companies in the details", async () => {
    const owners = { available: true, links: 9, note: null };
    networkApi({
      "GET /api/network/summary": () => ({
        status: 200,
        body: {
          ...summary,
          stats: { ...summary.stats, owner_links: 9, shared_owner_pairs: 1, shared_owner_cobid_tenders: 2 },
          owner_data: owners,
        },
      }),
      "GET /api/network/graph": () => ({
        status: 200,
        body: { ...graph, owner_edges: [{ source: "c:10", target: "c:12" }], owner_data: owners },
      }),
      "GET /api/network/companies/10": () => ({
        status: 200,
        body: {
          ...company,
          owner_data: owners,
          shared_owner_with: [{ id: 12, name: "Zantoruma Lab SHPK", cobids: 2 }],
        },
      }),
    });
    const user = userEvent.setup();
    renderAt("/rrjeti");
    expect(await screen.findByText("Kompani me pronar të përbashkët")).toBeInTheDocument();
    expect(screen.queryByText("Pa të dhëna për pronarët")).not.toBeInTheDocument();
    expect(await screen.findAllByTestId("owner-edge")).toHaveLength(1);

    await user.click(await screen.findByRole("button", { name: "Kompani: Floraquisara Farma SHPK" }));
    expect(await screen.findByText("Pronar i përbashkët me:")).toBeInTheDocument();
    expect(screen.getByText("ofertuan kundër njëra-tjetrës në 2 tenderë")).toBeInTheDocument();
    // The sister company is a link that selects it in the graph.
    const sister = screen.getAllByRole("button", { name: "Zantoruma Lab SHPK" });
    await user.click(sister[sister.length - 1]!);
    expect(
      screen.getByRole("button", { name: "Kompani: Zantoruma Lab SHPK" }),
    ).toHaveAttribute("aria-pressed", "true");
  });

  it("zooms, shows hidden weak links on request, lights up a hovered node and goes full screen", async () => {
    networkApi();
    const user = userEvent.setup();
    renderAt("/rrjeti");
    const svg = await screen.findByRole("img", { name: "Rrjeti i institucioneve dhe kompanive fituese" });
    const width = () => Number(svg.getAttribute("viewBox")!.split(" ")[2]);
    const links = () => svg.querySelectorAll("line:not([data-testid])").length;
    expect(width()).toBe(1040);

    // Zoom buttons change the view; "rikthe" brings the whole graph back.
    await user.click(screen.getByRole("button", { name: "Zmadho" }));
    expect(width()).toBeCloseTo(1040 / 1.5);
    await user.click(screen.getByRole("button", { name: "Zvogëlo" }));
    await user.click(screen.getByRole("button", { name: "Zvogëlo" }));
    expect(width()).toBeGreaterThan(1040);
    await user.click(screen.getByRole("button", { name: "Rikthe pamjen e plotë" }));
    expect(width()).toBe(1040);

    // Links with a single win are hidden until asked for.
    expect(links()).toBe(2);
    await user.click(screen.getByRole("button", { name: "Shfaq edhe 2 lidhjet me 1 fitore" }));
    expect(links()).toBe(4);
    await user.click(screen.getByRole("button", { name: "Fshih lidhjet me 1 fitore" }));
    expect(links()).toBe(2);

    // Hovering a node shows a tooltip and its own weak link, and dims the others.
    await user.hover(screen.getByRole("button", { name: "Kompani: Floraquisara Farma SHPK" }));
    const tip = await screen.findByRole("tooltip");
    expect(within(tip).getByText("Floraquisara Farma SHPK")).toBeInTheDocument();
    expect(within(tip).getByText(/2 lidhje/)).toBeInTheDocument();
    expect(links()).toBe(3);
    expect(screen.getByRole("button", { name: "Kompani: Zantoruma Lab SHPK" })).toHaveAttribute("fill-opacity", "0.15");
    expect(screen.getByRole("button", { name: "Kompani: Mirelvento Med SHPK" })).toHaveAttribute("fill-opacity", "0.15");
    expect(screen.getByRole("button", { name: "Institucion: Qendra Shëndetësore Tavoreni" })).toHaveAttribute(
      "fill-opacity",
      "0.95",
    );

    // The legend names the marks.
    expect(screen.getByText("Pronar i përbashkët")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Ekran i plotë" }));
    expect(screen.getByRole("region", { name: "Grafi i rrjetit" })).toHaveClass("fixed");
    await user.click(screen.getByRole("button", { name: "Dil nga ekrani i plotë" }));
    expect(screen.getByRole("region", { name: "Grafi i rrjetit" })).not.toHaveClass("fixed");
  });

  it("says when the network has not been computed yet", async () => {
    networkApi({
      "GET /api/network/summary": () => ({
        status: 200,
        body: { computed: false, model_version: null, stats: null, owner_data: null },
      }),
    });
    renderAt("/rrjeti");
    expect(await screen.findByText("Rrjeti nuk është llogaritur ende")).toBeInTheDocument();
  });
});
