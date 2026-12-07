import { useEffect, useState } from "react";
import { formatNumber } from "./format";

/**
 * "Eksploro modelin": what-if exploration of risk model v2. The server re-ranks the
 * tenders from the stored v2 values; nothing is stored and the v2 scores never change.
 */

export type Unit = "count" | "percent" | "p" | "decimal";

export interface ThresholdSpec {
  default: number;
  min: number;
  max: number;
  step: number;
  name: string;
  op: string;
  unit: Unit;
  stricter_only: boolean;
  note: string | null;
}

export interface IndicatorSpec {
  code: string;
  label: string;
  weight: number;
  fired_v2: number;
  network: boolean;
  threshold: ThresholdSpec | null;
}

export interface Settings {
  weights: Record<string, number>;
  thresholds: Record<string, number>;
  anomaly_weight: number;
}

export interface Preset extends Settings {
  code: string;
  label: string;
  description: string;
}

export interface WhatIfMeta {
  exploration: true;
  stored: false;
  notice: string;
  base_version: string | null;
  n_tenders: number;
  top_n: number;
  anomaly_weight: number;
  indicators: IndicatorSpec[];
  presets: Preset[];
}

export type Status = "entered" | "up" | "down" | "same" | "left";

export interface RankRow {
  id: number;
  key: string;
  title: string | null;
  subsector: string | null;
  score_v2: number;
  score: number;
  rank_v2: number;
  rank: number;
  /** rank_v2 − rank: positive moved up. */
  move: number;
  status: Status;
}

export interface WhatIfResult {
  exploration: true;
  stored: false;
  notice: string;
  base_version: string;
  is_v2: boolean;
  changed: string[];
  n_tenders: number;
  top_n: number;
  summary: {
    entered: number;
    left: number;
    up: number;
    down: number;
    same: number;
    scores_changed: number;
    high_v2: number;
    high: number;
    high_entered: number;
    high_left: number;
    spearman: number;
  };
  fired: Record<string, number>;
  fired_v2: Record<string, number>;
  top: RankRow[];
  left: RankRow[];
}

export const META_PATH = "/api/whatif/meta";
export const RANK_PATH = "/api/whatif/rank";

/** The frozen v2 settings, read from the meta. */
export function v2Settings(meta: WhatIfMeta): Settings {
  const v2 = meta.presets.find((p) => p.code === "v2");
  if (v2) return { weights: { ...v2.weights }, thresholds: { ...v2.thresholds }, anomaly_weight: v2.anomaly_weight };
  return {
    weights: Object.fromEntries(meta.indicators.map((i) => [i.code, i.weight])),
    thresholds: Object.fromEntries(
      meta.indicators.filter((i) => i.threshold).map((i) => [i.code, i.threshold!.default]),
    ),
    anomaly_weight: meta.anomaly_weight,
  };
}

const close = (a: number | undefined, b: number | undefined) =>
  a !== undefined && b !== undefined && Math.abs(a - b) < 1e-9;

export function sameSettings(a: Settings, b: Settings): boolean {
  const keys = (x: Record<string, number>, y: Record<string, number>) =>
    new Set([...Object.keys(x), ...Object.keys(y)]);
  for (const k of keys(a.weights, b.weights)) if (!close(a.weights[k], b.weights[k])) return false;
  for (const k of keys(a.thresholds, b.thresholds))
    if (!close(a.thresholds[k], b.thresholds[k])) return false;
  return close(a.anomaly_weight, b.anomaly_weight);
}

/** Which knobs differ from the reference: indicator codes, plus "anomaly". */
export function changedFrom(s: Settings, ref: Settings): string[] {
  const out = new Set<string>();
  for (const k of Object.keys(ref.weights)) if (!close(s.weights[k], ref.weights[k])) out.add(k);
  for (const k of Object.keys(ref.thresholds))
    if (!close(s.thresholds[k], ref.thresholds[k])) out.add(k);
  if (!close(s.anomaly_weight, ref.anomaly_weight)) out.add("anomaly");
  return [...out];
}

/** The settings of one indicator put back to v2, the others kept. */
export function resetOne(s: Settings, ref: Settings, code: string): Settings {
  if (code === "anomaly") return { ...s, anomaly_weight: ref.anomaly_weight };
  const thresholds = { ...s.thresholds };
  if (code in ref.thresholds) thresholds[code] = ref.thresholds[code]!;
  return { ...s, weights: { ...s.weights, [code]: ref.weights[code]! }, thresholds };
}

/** Body for /api/whatif/rank, rounded so slider float noise never reaches the server. */
export function requestBody(s: Settings): Settings {
  const r = (v: number) => Math.round(v * 1e6) / 1e6;
  return {
    weights: Object.fromEntries(Object.entries(s.weights).map(([k, v]) => [k, r(v)])),
    thresholds: Object.fromEntries(Object.entries(s.thresholds).map(([k, v]) => [k, r(v)])),
    anomaly_weight: r(s.anomaly_weight),
  };
}

/** A threshold value in words: "98,5%", "3", "0,10". */
export function formatThreshold(v: number, unit: Unit): string {
  if (unit === "percent") {
    const pct = Math.round(v * 1000) / 10;
    return `${formatNumber(pct, Number.isInteger(pct) ? 0 : 1)}%`;
  }
  if (unit === "count") return formatNumber(v);
  return formatNumber(v, 2);
}

export function formatWeight(v: number): string {
  return formatNumber(v, 2);
}

/** How a tender moved: "▲ 12", "▼ 3", "hyri nga #312", "doli në #75", "pa ndryshim". */
export function moveText(r: RankRow, topN: number): string {
  if (r.status === "entered") return `hyri nga #${formatNumber(r.rank_v2)}`;
  if (r.status === "left") return `doli në #${formatNumber(r.rank)}`;
  if (r.move > 0) return `▲ ${formatNumber(r.move)}`;
  if (r.move < 0) return `▼ ${formatNumber(-r.move)}`;
  return r.rank <= topN ? "pa ndryshim" : "";
}

/** A value that follows ``value`` after it has stopped changing for ``ms``. */
export function useDebounced<T>(value: T, ms: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

/**
 * Geometry of the rank-change chart: one line per tender in either top N, from its v2
 * rank (left) to its new rank (right). Ranks past N sit on one "> N" row, a little below #N.
 */
export function slopeY(rank: number, topN: number, height: number, pad = 10): number {
  const row = rank > topN ? topN + 4 : rank;
  const usable = height - 2 * pad;
  return pad + ((row - 1) / (topN + 3)) * usable;
}
