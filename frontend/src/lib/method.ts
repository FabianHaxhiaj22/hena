/**
 * The arithmetic of the risk models, for the Metodologjia example. It mirrors
 * backend/app/risk/v2 and backend/app/risk/v3 (which are not changed); the example checks
 * the result against the values the model stored.
 */

/** v2: indicators combined as independent evidence (noisy-OR): 1 − Π(1 − weight × strength). */
export function ruleScore(items: { weight: number; strength: number }[]): number {
  return 1 - items.reduce((p, i) => p * (1 - i.weight * i.strength), 1);
}

/** 90% indicators, 10% anomaly detector (v2 and v3). */
export function combined(rule: number, anomaly: number): number {
  return 0.9 * rule + 0.1 * anomaly;
}

/** v3's families of evidence, in the order that breaks ties (backend/app/risk/v3/config.py). */
export const FAMILIES_V3: Record<string, string[]> = {
  competition: ["single_bidder", "high_bid_ratio", "short_deadline", "non_open_procedure"],
  splitting: ["split_purchase"],
  supplier: ["repeat_winner"],
  collusion: ["bid_rotation", "shared_owner_cobid"],
  appeal: ["upheld_appeal_same_winner"],
  context: ["upheld_appeal_institution", "buyer_concentration"],
};
export const CONTEXT_FAMILY = "context";
/** Every tender-level family after the strongest counts (1 + this) times. */
export const CORROBORATION = 1;

export const FAMILY_NAMES: Record<string, string> = {
  competition: "Konkurrenca",
  splitting: "Copëzimi",
  supplier: "Furnitori",
  collusion: "Marrëveshja",
  appeal: "Ankesa",
  context: "Konteksti i blerësit",
};

export interface FamilyPart {
  family: string;
  /** −Σ ln(1 − weight × strength) of its indicators (v2's evidence inside the family). */
  evidence: number;
  /** 1 for the strongest tender-level family and for the context, 1 + c for the others. */
  multiplier: number;
}

/**
 * v3: inside a family the indicators add up as in v2; every tender-level family after the
 * strongest counts double (corroboration); the buyer's context is added once.
 */
export function ruleScoreV3(items: { code: string; weight: number; strength: number }[]): {
  rule: number;
  families: FamilyPart[];
} {
  const ev: Record<string, number> = {};
  for (const [f, codes] of Object.entries(FAMILIES_V3)) {
    ev[f] = items
      .filter((i) => codes.includes(i.code))
      .reduce((s, i) => s - Math.log(1 - Math.min(i.weight * i.strength, 1 - 1e-12)), 0);
  }
  const tenderLevel = Object.keys(FAMILIES_V3).filter((f) => f !== CONTEXT_FAMILY);
  // Ties go to the first family in FAMILIES_V3 order, as in the backend (argmax).
  const strongest = tenderLevel.reduce((best, f) => (ev[f]! > ev[best]! ? f : best), tenderLevel[0]!);
  const families: FamilyPart[] = Object.keys(FAMILIES_V3)
    .filter((f) => ev[f]! > 0)
    .map((f) => ({
      family: f,
      evidence: ev[f]!,
      multiplier: f === CONTEXT_FAMILY || f === strongest ? 1 : 1 + CORROBORATION,
    }));
  const total = families.reduce((s, p) => s + p.evidence * p.multiplier, 0);
  return { rule: 1 - Math.exp(-total), families };
}
