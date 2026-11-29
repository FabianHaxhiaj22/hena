/** Types of the Phase 3.3 API: document analysis and "Ma shpjego". */

export interface TenderRef {
  id: number;
  key: string;
  title: string | null;
  has_document: boolean;
}

export interface Explanation {
  tender: { id: number; key: string };
  mode: "llm" | "template";
  provider?: string;
  llm_model?: string;
  paragraphs: string[];
  fallback_reason: string | null;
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
