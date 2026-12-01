/**
 * The two arithmetic steps of risk model v2, for the Metodologjia example. They mirror
 * backend/app/risk (which is not changed); the example checks the result against the
 * values the model stored.
 */

/** Indicators combined as independent evidence (noisy-OR): 1 − Π(1 − weight × strength). */
export function ruleScore(items: { weight: number; strength: number }[]): number {
  return 1 - items.reduce((p, i) => p * (1 - i.weight * i.strength), 1);
}

/** 90% indicators, 10% anomaly detector. */
export function combined(rule: number, anomaly: number): number {
  return 0.9 * rule + 0.1 * anomaly;
}
