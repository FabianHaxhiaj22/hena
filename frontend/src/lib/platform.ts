/** Types and helpers of the platform API: search, tender, company, institutions, dashboard. */

import type { RotationGroup, RotationPair, Counterpart } from "./network";
import type { Jump, SparkPoint } from "./trends";

export type LevelCode = "ulet" | "mesem" | "larte";

/** Colour classes per level. Red ("risk") only for i lartë; every level also has a meter. */
export const LEVELS: { code: LevelCode; label: string; text: string; badge: string; bar: string }[] = [
  { code: "ulet", label: "i ulët", text: "text-risk-low", badge: "bg-risk-low-bg text-risk-low", bar: "bg-chart-soft" },
  { code: "mesem", label: "i mesëm", text: "text-risk-mid", badge: "bg-risk-mid-bg text-risk-mid", bar: "bg-risk-mid" },
  { code: "larte", label: "i lartë", text: "text-risk", badge: "bg-risk-bg text-risk", bar: "bg-risk" },
];
export const LEVEL_BY_CODE = Object.fromEntries(LEVELS.map((l) => [l.code, l])) as Record<
  LevelCode,
  (typeof LEVELS)[number]
>;

/** Short names of the eleven indicators (v2 and v3 share them), for chips and filters. */
export const FLAG_SHORT: Record<string, string> = {
  single_bidder: "Një ofertues",
  high_bid_ratio: "Afër fondit limit",
  short_deadline: "Afat i shkurtër",
  non_open_procedure: "Procedurë jo e hapur",
  split_purchase: "Blerje të copëzuara",
  upheld_appeal_institution: "Ankesë te institucioni",
  repeat_winner: "Fitues i përsëritur",
  upheld_appeal_same_winner: "Ankesë e pranuar, i njëjti fitues",
  bid_rotation: "Rotacion ofertash",
  shared_owner_cobid: "Pronar i përbashkët",
  buyer_concentration: "Përqendrim i blerësit",
};

export const FLAG_GROUP_LABELS: Record<string, string> = {
  tender: "Tenderi",
  ankesa: "Ankesat në KPP",
  rrjeti: "Rrjeti i fituesve",
};

export interface Ref {
  id: number;
  name: string | null;
}

export interface TenderItem {
  id: number;
  key: string;
  reference: string | null;
  title: string | null;
  announced_on: string | null;
  procedure: string | null;
  institution: Ref | null;
  winner: (Ref & { nipt: string | null }) | null;
  ceiling: number | null;
  value: number | null;
  num_bidders: number | null;
  subsector: { code: string; name: string } | null;
  score: number | null;
  level: LevelCode | null;
  flags: string[];
}

export interface SearchResult {
  total: number;
  page: number;
  page_size: number;
  pages: number;
  model?: ModelCode;
  model_version: string | null;
  items: TenderItem[];
}

/** Risk models: v3 is the app's model on every page; the tender search can switch to v2
 * (the previous model), and "Eksploro modelin" explores v2. */
export type ModelCode = "v2" | "v3";
export const DEFAULT_MODEL: ModelCode = "v3";

export interface ModelInfo {
  code: ModelCode;
  label: string;
  version: string | null;
}

/** The model chosen in the URL (?model=v2); anything else means the default, v3. */
export function modelOf(sp: URLSearchParams): ModelCode {
  return sp.get("model") === "v2" ? "v2" : DEFAULT_MODEL;
}

export interface RiskMeta {
  model_version: string | null;
  /** The app's model: v3 when its scores are stored, otherwise v2. */
  default_model?: ModelCode;
  models?: ModelInfo[];
  graph_version: string | null;
  levels: { code: LevelCode; label: string; min: number; max: number | null }[];
  flags: { code: string; label: string; group: string }[];
  subsectors: { code: string; name: string }[];
  weights: Record<string, number> | null;
  disclaimer: string;
}

export interface Reason {
  kind: "flag" | "feature" | "none";
  code: string;
  label: string;
  display: string | null;
  contribution: number;
  strength?: number;
}

export interface FlagRow {
  code: string;
  label: string;
  group: string;
  /** v3's family of evidence (null on v2). */
  family?: string | null;
  triggered: boolean;
  strength: number;
  weight: number | null;
  observed: number | null;
  threshold: number | null;
  evidence: string | null;
}

export interface TenderDetail {
  tender: {
    id: number;
    key: string;
    reference: string | null;
    title: string | null;
    status: string | null;
    procedure: string | null;
    contract_type: string | null;
    announced_on: string | null;
    submission_deadline: string | null;
    awarded_on: string | null;
    ceiling: number | null;
    value: number | null;
    bid_ratio: number | null;
    num_bidders: number | null;
    cpv_code: string | null;
    institution: { id: number; name: string; city: string | null } | null;
    winner: { id: number; name: string; nipt: string | null } | null;
  };
  bids: {
    company: { id: number; name: string; nipt: string | null };
    value: number | null;
    rank: number | null;
    is_winner: boolean | null;
    is_disqualified: boolean | null;
  }[];
  appeals: {
    complaint_number: string | null;
    filed_on: string | null;
    decided_on: string | null;
    decision_type: string | null;
    upheld: boolean | null;
    complainant: Ref | null;
  }[];
  /** The model the page shows: the app's model (v3 when stored). */
  model?: ModelCode;
  risk: {
    model_version: string;
    score: number;
    level: LevelCode;
    rule_component: number | null;
    anomaly_component: number | null;
    reasons: Reason[];
  } | null;
  flags: FlagRow[];
  network: {
    model_version: string;
    rotation: {
      flag: boolean;
      score: number | null;
      partner: Ref | null;
      pair: RotationPair | null;
      /** v3 (graph 1.3): the group whose win this tender is. */
      group?: RotationGroup | null;
      method?: "graph-1.2" | "graph-1.3";
    };
    shared_owner: { flag: boolean; pairs: [Ref, Ref][] };
    concentration: {
      buyer_hhi: number | null;
      buyer_topk_share: number | null;
      top_k: number | null;
      effective_suppliers: number | null;
      winner_share_value: number | null;
      winner_share_count: number | null;
    };
    same_community: boolean | null;
    winner_community: number | null;
    institution_community: number | null;
  } | null;
  subsector: {
    rules: { code: string; name: string } | null;
    classifier: { code: string; name: string; confidence: number | null; model_version: string | null } | null;
    agree: boolean | null;
  };
  document: { available: boolean; analyses: number };
  disclaimer: string;
}

export interface FlagCount {
  code: string;
  label: string;
  count: number;
  share: number | null;
}

export interface RiskOverview {
  scored: number;
  avg_score: number | null;
  levels: Partial<Record<LevelCode, number>>;
  flags: FlagCount[];
}

export interface YearRow {
  year: number;
  tenders: number;
  value: number;
  avg_score: number | null;
  single_bid_share: number | null;
  high: number;
}

export interface CompanyProfile {
  id: number;
  name: string;
  nipt: string | null;
  city: string | null;
  stats: { wins: number; bids: number; win_rate: number | null; total_value: number; n_buyers: number };
  risk: RiskOverview;
  by_year: YearRow[];
  institutions: Counterpart[];
  sisters: { id: number; name: string; cobids: number }[];
  rotation: RotationPair[];
  rotation_groups?: RotationGroup[] | null;
  network: {
    community: number | null;
    n_co_bidders: number;
    top_buyer_share: number | null;
    rotation_pairs: number;
    shared_owner_companies: number;
    shared_owner_cobids: number;
  } | null;
  model_version: string | null;
  graph_version: string | null;
}

export interface InstitutionRow {
  id: number;
  name: string;
  city: string | null;
  tenders: number;
  value: number;
  avg_score: number | null;
  high_share: number | null;
  single_bid_share: number | null;
  hhi: number | null;
  top1_share: number | null;
  top1: Ref | null;
  topk_share: number | null;
  top_k: number | null;
  n_suppliers: number | null;
  effective_suppliers: number | null;
  rotation_pairs: number | null;
  community: number | null;
  /** Average risk per year (the leaderboard's sparkline); not on the detail page. */
  trend?: SparkPoint[];
  /** Unusual years in the last years of the data (the "Me rritje të dukshme" filter). */
  recent_jumps?: Jump[];
}

export interface InstitutionDetail extends InstitutionRow {
  rank: number | null;
  ranked: number;
  risk: RiskOverview;
  by_year: YearRow[];
  suppliers: Counterpart[];
  rotation: RotationPair[];
  rotation_groups?: RotationGroup[] | null;
  appeals: { total: number; upheld: number };
  model_version: string | null;
  graph_version: string | null;
}

export interface Dashboard {
  model_version: string | null;
  scored: number;
  with_flag: number;
  levels: Partial<Record<LevelCode, number>>;
  flags: FlagCount[];
  by_year: YearRow[];
  subsectors: { code: string; name: string; tenders: number; value: number; single_bid_share: number | null }[];
  top_tenders: TenderItem[];
  top_institutions: InstitutionRow[];
}

/* ----------------------------------------------------------------- search filters
 * The page's URL parameters are the API's query parameters, so a link to a filtered
 * search is just "/tenderet?flag=bid_rotation&level=larte".
 */

export const MULTI_KEYS = ["subsector", "flag", "level"] as const;
export const SINGLE_KEYS = [
  "q",
  "date_from",
  "date_to",
  "institution",
  "company",
  "value_min",
  "value_max",
  "sort",
  "model",
] as const;

export const SORTS: { code: string; label: string }[] = [
  { code: "score_desc", label: "Rreziku (më i larti së pari)" },
  { code: "score_asc", label: "Rreziku (më i ulëti së pari)" },
  { code: "date_desc", label: "Data (më të rejat)" },
  { code: "date_asc", label: "Data (më të vjetrat)" },
  { code: "value_desc", label: "Vlera (më e larta)" },
  { code: "value_asc", label: "Vlera (më e ulëta)" },
];

/** The filter part of the URL (no page), in a stable order. */
export function filterParams(sp: URLSearchParams): URLSearchParams {
  const out = new URLSearchParams();
  for (const k of SINGLE_KEYS) {
    const v = sp.get(k);
    if (v) out.set(k, v);
  }
  for (const k of MULTI_KEYS) for (const v of sp.getAll(k)) if (v) out.append(k, v);
  return out;
}

export function searchApiPath(sp: URLSearchParams, pageSize = 25): string {
  const q = filterParams(sp);
  const page = Number(sp.get("page") ?? "1");
  q.set("page", String(Number.isFinite(page) && page > 0 ? Math.floor(page) : 1));
  q.set("page_size", String(pageSize));
  return `/api/tenders?${q.toString()}`;
}

export function exportPath(sp: URLSearchParams): string {
  const q = filterParams(sp).toString();
  return `/api/tenders/export.csv${q ? `?${q}` : ""}`;
}

export function countActive(sp: URLSearchParams): number {
  const f = filterParams(sp);
  f.delete("sort");
  f.delete("model"); // a view of the list, not a filter
  return [...f.keys()].length;
}

/** Link to the tender search with these filters. */
export function searchLink(params: Record<string, string | number | string[]>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (Array.isArray(v)) v.forEach((x) => q.append(k, x));
    else q.set(k, String(v));
  }
  return `/tenderet?${q.toString()}`;
}

export const NETWORK_LINK = {
  company: (id: number) => `/rrjeti?nyje=c:${id}`,
  institution: (id: number) => `/rrjeti?nyje=i:${id}`,
};
