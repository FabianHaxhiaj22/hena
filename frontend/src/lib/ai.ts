/** Types of the Phase 3.3 API: document analysis and "Ma shpjego". */

export interface TenderRef {
  id: number;
  key: string;
  title: string | null;
  has_document: boolean;
}

/** Why the language model was not used. The API sends only these codes (never error
 * text; the details stay in the server log); the Albanian wording lives here. */
export const FALLBACK_REASONS = {
  disabled: "modeli gjuhësor është i çaktivizuar",
  no_key: "nuk ka çelës API për modelin gjuhësor",
  unknown_provider: "ofruesi i modelit gjuhësor nuk njihet",
  key_rejected: "ofruesi nuk e pranoi çelësin API",
  rate_limited: "ofruesi kufizoi numrin e kërkesave",
  provider_error: "gabim te ofruesi i modelit gjuhësor",
  unreachable: "ofruesi i modelit gjuhësor nuk u arrit",
  declined: "modeli nuk pranoi ta shkruante",
  truncated: "përgjigjja e modelit u ndërpre",
  empty_answer: "modeli ktheu një përgjigje bosh",
  invalid_answer: "përgjigjja e modelit nuk ishte e vlefshme",
  guard_rejected: "teksti i modelit përmendte një numër ose emër që nuk është te të dhënat",
} as const;

export type FallbackReason = keyof typeof FALLBACK_REASONS;

/** The Albanian text for a reason code; an unknown code gets a generic text, never shown raw. */
export function fallbackReasonText(code: string): string {
  return Object.hasOwn(FALLBACK_REASONS, code)
    ? FALLBACK_REASONS[code as FallbackReason]
    : "modeli gjuhësor nuk u përdor";
}

export interface Explanation {
  tender: { id: number; key: string };
  mode: "llm" | "template";
  provider?: string;
  llm_model?: string;
  paragraphs: string[];
  fallback_reason: FallbackReason | null;
  cached: boolean;
  disclaimer: string;
}

export interface TailoredRequirement {
  text: string;
  brand: string | null;
  reason: string;
}

export interface DocumentAnalysis {
  mode: "llm" | "rules";
  provider: string | null;
  llm_model: string | null;
  item: string | null;
  quantity: number | null;
  unit: string | null;
  quantity_evidence: string | null;
  unit_price: number | null;
  tailored: boolean;
  tailored_requirements: TailoredRequirement[];
  fallback_reason: string | null;
}

export interface TenderDocument {
  tender: { id: number; key: string; title: string | null };
  document: { key: string; kind: string; text: string };
  analyses: DocumentAnalysis[];
  note: string;
}

export const MODE_LABELS: Record<string, string> = {
  llm: "Model gjuhësor (LLM)",
  rules: "Rregulla",
  template: "Shabllon",
};
