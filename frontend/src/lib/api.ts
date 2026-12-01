export type Role = "admin" | "analyst" | "viewer";

export interface User {
  id: number;
  username: string;
  display_name: string | null;
  role: Role;
  is_active: boolean;
  must_change_password: boolean;
  created_at: string;
  last_login_at: string | null;
  /** When the first-time walkthrough was finished or skipped; null shows it. */
  tour_seen_at?: string | null;
}

/** Returned once, when an account is created or its password is reset. */
export interface OneTimeCredentials {
  user: User;
  username: string;
  password: string;
}

export interface Overview {
  tenders: number;
  companies: number;
  institutions: number;
  appeals: number;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function detailToMessage(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return "Të dhënat e formularit nuk janë të vlefshme.";
  return "Ndodhi një gabim. Provoni përsëri.";
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  // Required by the backend on every state-changing request (CSRF guard).
  headers.set("X-Hena-Request", "1");
  if (init.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  let res: Response;
  try {
    res = await fetch(path, { ...init, headers, credentials: "same-origin" });
  } catch {
    throw new ApiError(0, "Serveri nuk po përgjigjet. Kontrolloni lidhjen.");
  }
  if (!res.ok) {
    let message = `Gabim ${res.status}`;
    try {
      message = detailToMessage((await res.json()).detail);
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, message);
  }
  return (await res.json()) as T;
}

export const post = <T>(path: string, body?: unknown) =>
  api<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const patch = <T>(path: string, body: unknown) =>
  api<T>(path, { method: "PATCH", body: JSON.stringify(body) });

export const ROLE_LABELS: Record<Role, string> = {
  admin: "Administrator",
  analyst: "Analist",
  viewer: "Lexues",
};

export const ROLE_DESCRIPTIONS: Record<Role, string> = {
  admin: "Menaxhon përdoruesit dhe të gjitha të dhënat.",
  analyst: "Shikon të dhënat dhe etiketon tenderët.",
  viewer: "Vetëm shikon të dhënat.",
};
