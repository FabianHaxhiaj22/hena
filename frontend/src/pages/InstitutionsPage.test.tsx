import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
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
};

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
});
