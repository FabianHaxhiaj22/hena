import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import type { User } from "../lib/api";
import { TOUR_STEPS } from "../lib/tour";
import { makeQueryClient, routes } from "../routes";

const base: User = {
  id: 1,
  username: "ana",
  display_name: "Ana",
  role: "viewer",
  is_active: true,
  must_change_password: false,
  created_at: "2026-01-01T10:00:00Z",
  last_login_at: null,
  tour_seen_at: null,
};

function setup(user: User, path = "/") {
  const calls: { url: string; method: string }[] = [];
  let me = user;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      calls.push({ url, method });
      let body: unknown = null;
      if (url === "/api/auth/me") body = me;
      if (url === "/api/auth/tour-seen" && method === "POST") {
        me = { ...me, tour_seen_at: "2026-12-01T12:00:00Z" };
        body = me;
      }
      return new Response(JSON.stringify(body ?? { detail: "x" }), {
        status: body ? 200 : 404,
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
  return { calls, router };
}

afterEach(() => vi.unstubAllGlobals());

describe("first-time walkthrough", () => {
  it("opens on the first login, walks through the steps and is remembered when finished", async () => {
    const user = userEvent.setup();
    const { calls } = setup(base);
    const dialog = await screen.findByRole("dialog", { name: "Mirë se vini në Hëna" });
    expect(within(dialog).getByText(`1 / ${TOUR_STEPS.length}`)).toBeInTheDocument();
    expect(TOUR_STEPS.length).toBeGreaterThanOrEqual(5);
    expect(TOUR_STEPS.length).toBeLessThanOrEqual(6);

    for (let i = 1; i < TOUR_STEPS.length; i++) {
      await user.click(screen.getByRole("button", { name: "Para" }));
      expect(screen.getByRole("dialog", { name: TOUR_STEPS[i]!.title })).toBeInTheDocument();
    }
    await user.click(screen.getByRole("button", { name: "Mbrapa" }));
    expect(screen.getByRole("dialog", { name: TOUR_STEPS[TOUR_STEPS.length - 2]!.title })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Para" }));
    await user.click(screen.getByRole("button", { name: "Përfundo" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(calls.filter((c) => c.url === "/api/auth/tour-seen" && c.method === "POST")).toHaveLength(1);
  });

  it("can be skipped, and the help button opens it again from any page", async () => {
    const user = userEvent.setup();
    const { calls, router } = setup(base, "/metodologjia");
    // On the first login it takes the user to the home page.
    await screen.findByRole("dialog", { name: "Mirë se vini në Hëna" });
    expect(router.state.location.pathname).toBe("/");
    await user.click(screen.getByRole("button", { name: "Kalo udhëzuesin" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(calls.some((c) => c.url === "/api/auth/tour-seen")).toBe(true);

    await router.navigate("/rreth-nesh");
    await user.click(await screen.findByRole("button", { name: "Udhëzuesi" }));
    expect(await screen.findByRole("dialog", { name: "Mirë se vini në Hëna" })).toBeInTheDocument();
    expect(router.state.location.pathname).toBe("/");
    await user.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("does not open by itself for a user who has seen it", async () => {
    setup({ ...base, tour_seen_at: "2026-11-30T10:00:00Z" });
    expect(await screen.findByRole("heading", { level: 1 })).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

describe("Rreth nesh", () => {
  it("names the project, the university and the team with roles, and no contact details", async () => {
    setup({ ...base, tour_seen_at: "2026-11-30T10:00:00Z" }, "/rreth-nesh");
    expect(await screen.findByRole("heading", { level: 1, name: "Rreth nesh" })).toBeInTheDocument();
    expect(screen.getAllByText(/Universitetin Polis/).length).toBeGreaterThan(0);
    for (const [name, initials, role] of [
      ["Fabian Haxhiaj", "FH", "Të dhënat, cloud dhe analiza e rrjetit"],
      ["Avni Zeneli", "AZ", "Modeli i rrezikut dhe vlerësimi"],
      ["Arbi Varvarica", "AV", "Modeli gjuhësor dhe platforma"],
    ]) {
      const card = screen.getByRole("heading", { name }).closest("li")!;
      expect(within(card).getByText(initials!)).toBeInTheDocument();
      expect(within(card).getByText(role!)).toBeInTheDocument();
    }
    expect(screen.getByText(/me ndihmën e mjeteve të inteligjencës artificiale/)).toBeInTheDocument();
    const main = document.querySelector("main")!.textContent!;
    expect(main).not.toMatch(/@|\+355|tel\.|e-?mail/i);
    expect(screen.getByRole("link", { name: "Rreth nesh" })).toHaveAttribute("href", "/rreth-nesh");
  });
});
