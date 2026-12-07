import { ChevronDown, LogOut, Menu, Moon, Sun, UserCog, Users, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";
import { FooterNotice, Wordmark } from "../components/Brand";
import { cx } from "../components/ui/cx";
import { ROLE_LABELS, type User } from "../lib/api";
import { initials, navFor, type NavItem } from "../lib/nav";
import { useLogout } from "../lib/auth";
import { useTheme } from "../lib/theme";
import { useScrollReveal } from "../lib/motion";
import { useTour } from "../lib/tour";
import { HelpButton, Tour } from "./Tour";

function MastButton({
  onClick,
  label,
  children,
  className,
  ...rest
}: {
  onClick: () => void;
  label: string;
  children: ReactNode;
  className?: string;
  "aria-expanded"?: boolean;
  "data-tour"?: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className={cx(
        "inline-flex h-9 shrink-0 items-center gap-2 rounded-[3px] border border-mast-line px-2.5 text-sm font-medium whitespace-nowrap text-mast-fg hover:bg-white/10 focus-visible:outline-mast-fg",
        className,
      )}
      {...rest}
    >
      {children}
    </button>
  );
}

function UserMenu({ user, onLogout }: { user: User; onLogout: () => void }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);
  const item =
    "flex w-full items-center gap-3 px-4 py-2.5 text-left text-base text-text hover:bg-surface-2";
  return (
    <div ref={ref} className="relative">
      <MastButton
        onClick={() => setOpen(!open)}
        label="Llogaria"
        aria-expanded={open}
        className="w-9 justify-center px-0 font-bold"
      >
        {initials(user)}
      </MastButton>
      {open && (
        <div className="absolute right-0 z-50 mt-2 w-64 border border-rule bg-surface py-2 shadow-xl">
          <div className="border-b border-border px-4 pt-1 pb-3">
            <p className="truncate font-bold text-text">{user.display_name || user.username}</p>
            <p className="text-sm text-muted">
              @{user.username} · {ROLE_LABELS[user.role]}
            </p>
          </div>
          <Link to="/llogaria" className={item} onClick={() => setOpen(false)}>
            <UserCog className="size-4" aria-hidden="true" />
            Llogaria ime
          </Link>
          {user.role === "admin" && (
            <Link to="/admin/perdoruesit" className={item} onClick={() => setOpen(false)}>
              <Users className="size-4" aria-hidden="true" />
              Përdoruesit
            </Link>
          )}
          <button type="button" className={item} onClick={onLogout}>
            <LogOut className="size-4" aria-hidden="true" />
            Dil
          </button>
        </div>
      )}
    </div>
  );
}

/** Closes a popover on a click outside ``ref`` or on Escape, while ``open``. */
function useDismiss(open: boolean, ref: RefObject<HTMLElement | null>, close: () => void) {
  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (!ref.current?.contains(e.target as Node)) close();
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close();
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open, ref, close]);
}

/** One top-bar link: 15px and tight below xl, so the bar fits on one line from 1024px. */
const topLink = (active: boolean) =>
  cx(
    "flex items-center border-b-[3px] px-2 pt-[3px] text-[0.9375rem] font-medium whitespace-nowrap transition-colors xl:px-3 xl:text-base",
    active ? "border-mast-fg text-mast-fg" : "border-transparent text-mast-muted hover:text-mast-fg",
  );

function TopLink({ item, className }: { item: NavItem; className?: string }) {
  const { to, label, short } = item;
  return (
    <NavLink
      to={to}
      end={to === "/"}
      data-tour={`nav-${to.replace(/\//g, "") || "kreu"}`}
      aria-label={short ? label : undefined}
      title={short ? label : undefined}
      className={({ isActive }) => cx(topLink(isActive), className)}
    >
      {short ? (
        <>
          <span className="2xl:hidden">{short}</span>
          <span className="hidden 2xl:inline">{label}</span>
        </>
      ) : (
        label
      )}
    </NavLink>
  );
}

/** "Më shumë": the less-used pages, below 2xl. Above it they stand in the bar itself. */
function MoreMenu({ items }: { items: NavItem[] }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const location = useLocation();
  const close = useCallback(() => setOpen(false), []);
  useDismiss(open, ref, close);
  const [lastPath, setLastPath] = useState(location.pathname);
  if (lastPath !== location.pathname) {
    setLastPath(location.pathname);
    setOpen(false);
  }
  const active = items.some((i) => location.pathname.startsWith(i.to));
  return (
    <div ref={ref} className="relative flex 2xl:hidden">
      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        aria-controls="nav-more"
        className={cx(topLink(active || open), "gap-1 focus-visible:outline-mast-fg")}
      >
        Më shumë
        <ChevronDown className={cx("size-4 transition-transform", open && "rotate-180")} aria-hidden="true" />
      </button>
      {open && (
        <ul id="nav-more" className="absolute top-full left-0 z-50 mt-px w-56 border border-rule bg-surface py-2 shadow-xl">
          {items.map((i) => (
            <li key={i.to}>
              <NavLink
                to={i.to}
                className={({ isActive }) =>
                  cx(
                    "block border-l-4 px-4 py-2.5 text-base text-text hover:bg-surface-2",
                    isActive ? "border-rule font-semibold" : "border-transparent",
                  )
                }
              >
                {i.label}
              </NavLink>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function AppShell({
  user,
  nav: navProp,
  actions,
}: {
  user: User;
  nav?: NavItem[];
  /** Extra masthead buttons (e.g. the walkthrough's help button). */
  actions?: ReactNode;
}) {
  const nav = navProp ?? navFor(user);
  const [open, setOpen] = useState(false);
  const { theme, toggle } = useTheme();
  const logout = useLogout();
  const navigate = useNavigate();
  const location = useLocation();
  const tour = useTour(user);
  const mainRef = useRef<HTMLElement>(null);
  useScrollReveal(mainRef, location.pathname);

  // Close the phone menu whenever the page changes.
  const [lastPath, setLastPath] = useState(location.pathname);
  if (lastPath !== location.pathname) {
    setLastPath(location.pathname);
    setOpen(false);
  }

  const doLogout = () =>
    logout.mutate(undefined, { onSettled: () => navigate("/hyr", { replace: true }) });
  const themeLabel = theme === "dark" ? "Kalo në modalitetin e çelët" : "Kalo në modalitetin e errët";

  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="sr-only z-50 bg-surface px-4 py-2 text-text focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
      >
        Kalo te përmbajtja
      </a>
      <header className="sticky top-0 z-40 bg-mast text-mast-fg">
        <div className="container-page flex h-16 items-center gap-5 xl:gap-8">
          <Link to="/" aria-label="Hëna, kreu" className="shrink-0">
            <Wordmark />
          </Link>
          <nav aria-label="Navigimi kryesor" className="hidden h-full min-w-0 items-stretch gap-0.5 lg:flex xl:gap-1" data-tour="nav">
            {nav.map((item) => (
              <TopLink key={item.to} item={item} className={item.more ? "hidden 2xl:flex" : undefined} />
            ))}
            {nav.some((i) => i.more) && <MoreMenu items={nav.filter((i) => i.more)} />}
          </nav>
          <div className="ml-auto flex shrink-0 items-center gap-2">
            {actions}
            <HelpButton onClick={tour.start} />
            <MastButton onClick={toggle} label={themeLabel} className="hidden sm:inline-flex">
              {theme === "dark" ? <Sun className="size-4" aria-hidden="true" /> : <Moon className="size-4" aria-hidden="true" />}
              <span className="hidden xl:inline">{theme === "dark" ? "E çelët" : "E errët"}</span>
            </MastButton>
            <div className="hidden lg:block">
              <UserMenu user={user} onLogout={doLogout} />
            </div>
            <MastButton
              onClick={() => setOpen(true)}
              label="Hap menunë"
              aria-expanded={open}
              className="lg:hidden"
              data-tour="menu"
            >
              <Menu className="size-5" aria-hidden="true" />
            </MastButton>
          </div>
        </div>
      </header>

      {open && (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="Menuja">
          <div className="absolute inset-0 bg-black/50" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 right-0 flex w-80 max-w-[88vw] flex-col bg-surface shadow-2xl">
            <div className="flex h-16 items-center justify-between bg-mast px-4 text-mast-fg">
              <Wordmark />
              <MastButton onClick={() => setOpen(false)} label="Mbyll menunë" className="w-9 justify-center px-0">
                <X className="size-5" aria-hidden="true" />
              </MastButton>
            </div>
            <nav aria-label="Navigimi kryesor" className="flex flex-col py-2">
              {nav.map(({ to, label }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={to === "/"}
                  className={({ isActive }) =>
                    cx(
                      "border-l-4 px-5 py-3 text-lg font-semibold",
                      isActive ? "border-rule bg-surface-2 text-text" : "border-transparent text-text hover:bg-surface-2",
                    )
                  }
                >
                  {label}
                </NavLink>
              ))}
            </nav>
            <div className="mt-auto space-y-1 border-t border-border p-4">
              <p className="font-bold">{user.display_name || user.username}</p>
              <p className="pb-2 text-sm text-muted">
                @{user.username} · {ROLE_LABELS[user.role]}
              </p>
              <Link to="/llogaria" className="block py-2 text-base link">
                Llogaria ime
              </Link>
              {user.role === "admin" && (
                <Link to="/admin/perdoruesit" className="block py-2 text-base link">
                  Përdoruesit
                </Link>
              )}
              <div className="flex gap-2 pt-2">
                <button
                  type="button"
                  onClick={toggle}
                  className="flex flex-1 items-center justify-center gap-2 border border-rule px-3 py-2.5 text-base font-medium"
                >
                  {theme === "dark" ? <Sun className="size-4" aria-hidden="true" /> : <Moon className="size-4" aria-hidden="true" />}
                  {theme === "dark" ? "E çelët" : "E errët"}
                </button>
                <button
                  type="button"
                  onClick={doLogout}
                  className="flex flex-1 items-center justify-center gap-2 border border-rule px-3 py-2.5 text-base font-medium"
                >
                  <LogOut className="size-4" aria-hidden="true" />
                  Dil
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      <main id="main" ref={mainRef} className="container-page flex-1 py-8 lg:py-12">
        {/* Keyed by page, so each page fades in once when it is opened; sections below
            the fold rise in as they are scrolled to (useScrollReveal). */}
        <div key={location.pathname} className="page-enter">
          <Outlet />
        </div>
      </main>
      {tour.open && <Tour onClose={tour.close} />}
      <footer className="border-t border-border">
        <div className="container-page py-6">
          <FooterNotice />
        </div>
      </footer>
    </div>
  );
}
