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

  it("shows one synthetic-data notice and no per-value badges", async () => {
    mockApi({
      "GET /api/auth/me": () => ({ status: 200, body: admin }),
      "GET /api/stats/overview": () => ({
        status: 200,
        body: { tenders: 4414, companies: 365, institutions: 111, appeals: 122 },
      }),
    });
    renderAt("/");
    expect(await screen.findByRole("heading", { name: "Paneli" })).toBeInTheDocument();
    const notices = screen.getAllByText(
      "Të dhëna sintetike, të modeluara sipas statistikave reale të prokurimeve.",
    );
    expect(notices).toHaveLength(1);
    expect(notices[0]!.closest("footer")).not.toBeNull();
    expect(notices[0]!.closest("a")).toHaveAttribute("href", "/metodologjia");
    expect(screen.getByText(/Rezultati tregon sinjale rreziku/)).toBeInTheDocument();
    expect(document.querySelector("[data-origin]")).toBeNull();
    expect(screen.queryByText("I simuluar")).not.toBeInTheDocument();
    expect(screen.queryByText(/Sandbox/)).not.toBeInTheDocument();
    expect(await screen.findByText(/^4\s414$/)).toBeInTheDocument();
    // Development plan: Phase 2 is done, Phase 3 in progress.
    const phase2 = screen.getByText("Të dhënat sintetike").closest("li")!;
    expect(within(phase2).getByText("Përfunduar")).toBeInTheDocument();
    const phase3 = screen.getByText("Shtresa analitike").closest("li")!;
    expect(within(phase3).getByText("Në punë")).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/korrupsion(?!i\.)/i);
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
    expect(screen.getByRole("link", { name: "CC BY-NC-SA 4.0" })).toBeInTheDocument();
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
