import type { User } from "./api";

export interface NavItem {
  to: string;
  label: string;
}

export const NAV: NavItem[] = [
  { to: "/", label: "Kreu" },
  { to: "/tenderet", label: "Tenderët" },
  { to: "/institucionet", label: "Institucionet" },
  { to: "/rrjeti", label: "Rrjeti" },
  { to: "/metodologjia", label: "Metodologjia" },
  { to: "/rreth-nesh", label: "Rreth nesh" },
];

export function initials(user: User): string {
  const name = (user.display_name || user.username).trim();
  const parts = name.split(/[\s._-]+/).filter(Boolean);
  const two = parts.length > 1 ? parts[0]![0]! + parts[1]![0]! : name.slice(0, 2);
  return two.toUpperCase();
}
