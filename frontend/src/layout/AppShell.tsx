import {
  BookOpen,
  FileSearch,
  Landmark,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Network,
  Sun,
  UserCog,
  Users,
  X,
} from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router";
import { FooterNotice, Wordmark } from "../components/Brand";
import { cx } from "../components/ui/cx";
import { ROLE_LABELS, type User } from "../lib/api";
import { useLogout } from "../lib/auth";
import { useTheme } from "../lib/theme";

interface NavItem {
  to: string;
  label: string;
  icon: typeof Users;
  adminOnly?: boolean;
}

const NAV: NavItem[] = [
  { to: "/", label: "Paneli", icon: LayoutDashboard },
  { to: "/tenderet", label: "Tenderët", icon: FileSearch },
  { to: "/institucionet", label: "Institucionet", icon: Landmark },
  { to: "/rrjeti", label: "Rrjeti", icon: Network },
  { to: "/admin/perdoruesit", label: "Përdoruesit", icon: Users, adminOnly: true },
  { to: "/metodologjia", label: "Metodologjia", icon: BookOpen },
  { to: "/llogaria", label: "Llogaria ime", icon: UserCog },
];

function Nav({ user, onNavigate }: { user: User; onNavigate?: () => void }) {
  return (
    <nav aria-label="Navigimi kryesor" className="space-y-1">
      {NAV.filter((n) => !n.adminOnly || user.role === "admin").map(({ to, label, icon: Icon }) => (
        <NavLink
          key={to}
          to={to}
          end={to === "/"}
          onClick={onNavigate}
          className={({ isActive }) =>
            cx(
              "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
              isActive
                ? "bg-surface-2 text-text"
                : "text-muted hover:bg-surface-2/60 hover:text-text",
            )
          }
        >
          <Icon className="size-4" aria-hidden="true" />
          {label}
        </NavLink>
      ))}
    </nav>
  );
}

export function AppShell({ user }: { user: User }) {
  const [open, setOpen] = useState(false);
  const { theme, toggle } = useTheme();
  const logout = useLogout();
  const navigate = useNavigate();

  const doLogout = () =>
    logout.mutate(undefined, { onSettled: () => navigate("/hyr", { replace: true }) });

  const sidebar = (
    <div className="flex h-full flex-col gap-6 p-4">
      <Wordmark />
      <Nav user={user} onNavigate={() => setOpen(false)} />
      <div className="mt-auto space-y-3 border-t border-border pt-4">
        <div className="px-1">
          <p className="truncate text-sm font-medium text-text">
            {user.display_name || user.username}
          </p>
          <p className="text-xs text-muted">
            @{user.username} · {ROLE_LABELS[user.role]}
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={toggle}
            className="flex flex-1 items-center justify-center gap-2 rounded-lg border border-border px-3 py-2 text-sm text-muted hover:bg-surface-2 hover:text-text"
            aria-label={theme === "dark" ? "Kalo në modalitetin e çelët" : "Kalo në modalitetin e errët"}
          >
            {theme === "dark" ? <Sun className="size-4" /> : <Moon className="size-4" />}
            {theme === "dark" ? "E çelët" : "E errët"}
          </button>
          <button
            type="button"
            onClick={doLogout}
            className="flex flex-1 items-center justify-center gap-2 rounded-lg border border-border px-3 py-2 text-sm text-muted hover:bg-surface-2 hover:text-text"
          >
            <LogOut className="size-4" aria-hidden="true" />
            Dil
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[16rem_1fr]">
      {/* Desktop sidebar */}
      <aside className="sticky top-0 hidden h-dvh border-r border-border bg-surface lg:block">
        {sidebar}
      </aside>

      {/* Mobile top bar + drawer */}
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-border bg-surface/95 px-4 py-3 backdrop-blur lg:hidden">
        <Wordmark />
        <button
          type="button"
          onClick={() => setOpen(true)}
          aria-label="Hap menunë"
          aria-expanded={open}
          className="rounded-lg p-2 text-muted hover:bg-surface-2"
        >
          <Menu className="size-5" />
        </button>
      </header>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 max-w-[85vw] border-r border-border bg-surface shadow-xl">
            <button
              type="button"
              onClick={() => setOpen(false)}
              aria-label="Mbyll menunë"
              className="absolute top-3 right-3 rounded-lg p-2 text-muted hover:bg-surface-2"
            >
              <X className="size-5" />
            </button>
            {sidebar}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-col">
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          <Outlet />
        </main>
        <footer className="border-t border-border px-4 py-4 sm:px-6 lg:px-8">
          <FooterNotice />
        </footer>
      </div>
    </div>
  );
}
