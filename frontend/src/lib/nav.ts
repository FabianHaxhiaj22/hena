import type { User } from "./api";

export interface NavItem {
  to: string;
  label: string;
  /** A shorter label for the top bar below 2xl (1536px); the full label stays its name. */
  short?: string;
  /** Less-used pages: under "Më shumë" in the top bar below 2xl, inline above it. */
  more?: boolean;
}

export const NAV: NavItem[] = [
  { to: "/", label: "Kreu" },
  { to: "/tenderet", label: "Tenderët" },
  { to: "/institucionet", label: "Institucionet" },
  { to: "/rrjeti", label: "Rrjeti" },
  { to: "/eksploro", label: "Eksploro modelin", short: "Eksploro" },
  { to: "/metodologjia", label: "Metodologjia", more: true },
  { to: "/rreth-nesh", label: "Rreth nesh", more: true },
];

/** Analysts and admins also get the feedback page (labels are never shown to viewers). */
export function navFor(user: User): NavItem[] {
  if (user.role === "viewer") return NAV;
  const i = NAV.findIndex((n) => n.to === "/rrjeti") + 1;
  return [...NAV.slice(0, i), { to: "/vleresimet", label: "Vlerësimet" }, ...NAV.slice(i)];
}

export function initials(user: User): string {
  const name = (user.display_name || user.username).trim();
  const parts = name.split(/[\s._-]+/).filter(Boolean);
  const two = parts.length > 1 ? parts[0]![0]! + parts[1]![0]! : name.slice(0, 2);
  return two.toUpperCase();
}
