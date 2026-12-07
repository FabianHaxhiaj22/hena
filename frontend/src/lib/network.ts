/** Types of the company-graph API (/api/network/*). */

export type NodeKind = "institution" | "company";

export interface OwnerData {
  available: boolean;
  links: number;
  note: string | null;
}

export interface GraphNode {
  id: string; // "i:12" or "c:40"
  kind: NodeKind;
  entity_id: number;
  name: string;
  community: number;
  x: number;
  y: number;
  wins: number;
  value: number;
  rotation_pairs: number;
}

export interface GraphEdge {
  source: string;
  target: string;
  wins: number;
  value: number;
}

export interface Community {
  id: number;
  size: number;
  institutions: number;
  companies: number;
  internal_wins: number;
  internal_value: number;
  share_of_wins: number;
  rotation_pairs: number;
}

/** Two companies with at least one owner in common ("pronar i përbashkët"). */
export interface OwnerEdge {
  source: string;
  target: string;
}

export interface NetworkGraph {
  model_version: string;
  nodes: GraphNode[];
  edges: GraphEdge[];
  owner_edges: OwnerEdge[];
  communities: Community[];
  owner_data: OwnerData;
}

export interface NetworkSummary {
  computed: boolean;
  model_version: string | null;
  computed_at?: string;
  stats: {
    institutions: number;
    companies_in_graph: number;
    companies_total: number;
    edges: number;
    communities: number;
    largest_community: number;
    modularity: number;
    candidate_pairs: number;
    flagged_pairs: number;
    rotation_tenders: number;
    owner_links: number;
    shared_owner_pairs?: number;
    shared_owner_cobid_tenders?: number;
  } | null;
  config?: {
    rotation: {
      min_wins_each: number;
      max_contested_bids: number;
      min_alternation: number;
      max_p_chance: number;
    };
    top_k: number;
  };
  owner_data: OwnerData | null;
}

export interface Ref {
  id: number;
  name: string;
}

/** Possible bid rotation as risk model v3 judges it (graph 1.3): a small group of
 * companies taking turns at one buyer in one market, read from v3's stored flags. */
export interface RotationGroup {
  id: string;
  institution: { id: number; name: string | null };
  subsector: { code: string; name: string };
  members: { id: number; name: string | null; turns: number | null }[];
  changes: number | null;
  alternation: number | null;
  group_share: number | null;
  cover_bids: number;
  cell_tenders: number | null;
  p_turns: number | null;
  p_adjusted: number | null;
  strength: number;
  tenders: { id: number; key: string }[];
}

export interface RotationGroupList {
  model: "v2" | "v3";
  model_version: string | null;
  method: "graph-1.2" | "graph-1.3";
  groups: RotationGroup[];
}

export interface RotationPair {
  id: number;
  company_a: Ref;
  company_b: Ref;
  institution: Ref;
  subsector: { code: string; name: string };
  cell_tenders: number;
  wins_a: number;
  wins_b: number;
  bids_a: number;
  bids_b: number;
  co_bids_cell: number;
  co_bids_market: number;
  contested_bids: number;
  cover_bids: number;
  alternation: number;
  p_no_meeting: number;
  p_chance: number;
  joint_share: number;
  score: number;
  flagged: boolean;
}

export interface Counterpart {
  id: number;
  name: string;
  wins: number;
  value: number;
  share: number | null;
}

export interface CompanyDetail {
  kind: "company";
  id: number;
  name: string;
  nipt: string | null;
  signals: {
    community: number | null;
    n_buyers: number;
    wins: number;
    bids: number;
    win_rate: number | null;
    total_value: number;
    top_buyer_share: number | null;
    n_co_bidders: number;
    rotation_pairs: number;
    max_rotation_score: number | null;
    shared_owner_companies: number;
    shared_owner_cobids: number;
  } | null;
  buyers: Counterpart[];
  /** Sister companies; cobids = tenders where both bid. */
  shared_owner_with: { id: number; name: string; cobids: number }[];
  rotation: RotationPair[];
  /** v3's groups when the app runs on v3 (then use these, not the graph 1.2 pairs). */
  rotation_groups?: RotationGroup[] | null;
  owner_data: OwnerData;
}

export interface InstitutionDetail {
  kind: "institution";
  id: number;
  name: string;
  city: string | null;
  signals: {
    community: number | null;
    n_tenders: number;
    total_value: number;
    n_suppliers: number;
    top1_share: number | null;
    top_k: number;
    topk_share: number | null;
    hhi: number | null;
    effective_suppliers: number | null;
    top1_share_count: number | null;
    rotation_pairs: number;
  } | null;
  suppliers: Counterpart[];
  rotation: RotationPair[];
  rotation_groups?: RotationGroup[] | null;
}

export interface ConcentrationRow {
  institution: Ref;
  community: number | null;
  n_tenders: number;
  total_value: number;
  n_suppliers: number;
  top1: { id: number | null; name: string | null; share: number | null };
  top_k: number;
  topk_share: number | null;
  hhi: number | null;
  effective_suppliers: number | null;
}

/**
 * Categorical colours for the largest groups; the rest share a neutral grey. No red or
 * orange-red: in Hëna red means risk (rotation rings and shared-owner links).
 */
export const COMMUNITY_COLORS = [
  "#4e79a7",
  "#4f9a94",
  "#59a14f",
  "#8f6bb0",
  "#c9a227",
  "#9c755f",
  "#79a6d2",
  "#8a9a3b",
  "#c27ba0",
  "#6b7a8f",
];

export function communityColor(id: number | null | undefined): string {
  if (id === null || id === undefined) return "#a39d91";
  return COMMUNITY_COLORS[id] ?? "#a39d91";
}

/** People count from 1; community 0 is shown as "Grupi 1". */
export const communityLabel = (id: number | null | undefined) =>
  id === null || id === undefined ? "—" : `Grupi ${id + 1}`;
