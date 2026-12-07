import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import type { User } from "../lib/api";
import { makeQueryClient, routes } from "../routes";

const viewer: User = {
  id: 1,
  username: "ana",
  display_name: "Ana",
  role: "viewer",
  is_active: true,
  must_change_password: false,
  created_at: "2026-01-01T10:00:00Z",
  last_login_at: null,
  tour_seen_at: "2026-11-30T10:00:00Z",
};

const flags = Array.from({ length: 11 }, (_, i) => ({ code: `f${i}`, label: `F${i}`, group: "tender" }));

// 2013 to 2025 with an empty year between: the span counts both ends, 13 years.
const year = (y: number, tenders: number) => ({ year: y, tenders, value: 0, avg_score: null, single_bid_share: null, high: 0 });
const byYear = [year(2013, 340), year(2019, 0), year(2025, 280)];

function setup() {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      let body: unknown = null;
      if (url === "/api/auth/me") body = viewer;
      if (url === "/api/stats/dashboard") body = { scored: 4416, levels: {}, flags: [], by_year: byYear, subsectors: [], top_tenders: [] };
      if (url === "/api/risk/meta") body = { flags, levels: [], subsectors: [], weights: null, disclaimer: "" };
      return new Response(JSON.stringify(body ?? { detail: "x" }), {
        status: body ? 200 : 404,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  const router = createMemoryRouter(routes, { initialEntries: ["/rreth-nesh"] });
  render(
    <QueryClientProvider client={makeQueryClient()}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("Rreth nesh", () => {
  it("opens with one sentence on what Hëna does, under the page name", async () => {
    setup();
    expect(
      await screen.findByRole("heading", { level: 1, name: /Hëna tregon cilët tenderë të shëndetësisë duhen lexuar së pari/ }),
    ).toBeInTheDocument();
    expect(screen.getAllByText("Rreth nesh").length).toBeGreaterThan(0);
    expect(screen.getByText(/jo provë korrupsioni\. Të dhënat janë sintetike/)).toBeInTheDocument();
    // Reduced motion (and tests): the moon stands still.
    expect(document.querySelector("main svg animate")).toBeNull();
  });

  it("shows real figures: the tenders and indicators from the API, the rest from the repository", async () => {
    setup();
    const figures = (await screen.findByRole("heading", { name: "Hëna në shifra" })).closest("section")!;
    expect((await within(figures).findAllByText("4 416")).length).toBeGreaterThan(0);
    for (const [value, label] of [
      ["4 416", "tenderë të analizuar"],
      ["11", "tregues rreziku"],
      ["3", "modele rreziku"],
      ["4", "teste të verbëra"],
      ["13", "vite prokurimesh"],
    ]) {
      expect(within(figures).getAllByText(label!).length).toBeGreaterThan(0);
      expect(within(figures).getAllByText(value!).length).toBeGreaterThan(0);
    }
    // The years come from the data, not from a number typed in by hand; nothing counts pull
    // requests any more (that figure went stale with every merge).
    expect(within(figures).getByText(/Tenderë sintetikë të shëndetësisë, 2013–2025/)).toBeInTheDocument();
    expect(within(figures).queryByText("rishikime")).not.toBeInTheDocument();
  });

  it("has the pipeline, the journey, the principles, the stack and a link to Metodologjia", async () => {
    setup();
    await screen.findByRole("heading", { name: "Si funksionon" });
    const how = screen.getByRole("heading", { name: "Si funksionon" }).closest("section")!;
    expect(within(how).getAllByRole("listitem").map((li) => li.querySelector("h3")!.textContent)).toEqual([
      "Të dhënat",
      "Treguesit",
      "Rrjeti",
      "Modeli",
      "Pikët",
      "Shpjegimi",
    ]);
    expect(within(how).getByRole("link", { name: /Si llogaritet çdo hap/ })).toHaveAttribute("href", "/metodologjia");

    const journey = screen.getByRole("heading", { name: "Rrugëtimi" }).closest("section")!;
    const steps = within(journey).getAllByRole("listitem");
    expect(steps[0]).toHaveTextContent("Tetor 2026");
    expect(steps.at(-1)).toHaveTextContent("Modeli v3");
    for (const p of ["Sinjale, jo akuza", "Metodë e hapur", "Test i verbër"])
      expect(screen.getByRole("heading", { name: p })).toBeInTheDocument();
    const stack = screen.getByRole("list", { name: "Teknologjitë" });
    for (const t of ["FastAPI", "PostgreSQL", "React", "scikit-learn", "NetworkX", "Gemini", "Docker", "Prometheus", "Grafana"])
      expect(within(stack).getByText(t)).toBeInTheDocument();
  });

  it("names the team with roles and what each owns, the university, and no contact details", async () => {
    setup();
    await screen.findByRole("heading", { name: "Ekipi" });
    for (const [name, initials, role] of [
      ["Fabian Haxhiaj", "FH", "Të dhënat, cloud dhe analiza e rrjetit"],
      ["Avni Zeneli", "AZ", "Modeli i rrezikut dhe vlerësimi"],
      ["Arbi Varvarica", "AV", "Modeli gjuhësor dhe platforma"],
    ]) {
      const card = screen.getByRole("heading", { name }).closest("li")!;
      expect(within(card).getByText(initials!)).toBeInTheDocument();
      expect(within(card).getByText(role!)).toBeInTheDocument();
      expect(within(card).getAllByRole("listitem").length).toBe(3);
    }
    expect(screen.getByText(/Universitetin Polis/)).toBeInTheDocument();
    expect(screen.getByText(/ndihmën e mjeteve të inteligjencës artificiale/)).toBeInTheDocument();
    const main = document.querySelector("main")!.textContent!;
    expect(main).not.toMatch(/@|\+355|tel\.|e-?mail/i);
  });
});
