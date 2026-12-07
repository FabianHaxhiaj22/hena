import { useEffect, useState } from "react";
import { formatNumber } from "./format";

/**
 * "Eksploro modelin": what-if exploration of risk model v3 (the app's model, default) or
 * v2 (?model=v2). The server re-ranks the tenders from the frozen model's stored values;
 * nothing is stored and the frozen scores never change.
 */

export type WhatIfModel = "v3" | "v2";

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
  fired_frozen: number;
  network: boolean;
  /** v3: the family of evidence the indicator belongs to. */
  family: string | null;
  threshold: ThresholdSpec | null;
}

export interface Settings {
  weights: Record<string, number>;
  thresholds: Record<string, number>;
  anomaly_weight: number;
  /** v3 only: how much more each further family of evidence counts (1 = double). */
  corroboration?: number;
  /** v3 only: weight of the overall rank; the rest is the rank within the subsector. */
  overall_weight?: number;
}

export interface RangeSpec {
  default: number;
  min: number;
  max: number;
  step: number;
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
  model: WhatIfModel;
  base_version: string | null;
  n_tenders: number;
  top_n: number;
  anomaly_weight: number;
  indicators: IndicatorSpec[];
  presets: Preset[];
  corroboration?: RangeSpec;
  overall_weight?: RangeSpec;
}

export type Status = "entered" | "up" | "down" | "same" | "left";

export interface RankRow {
  id: number;
  key: string;
  title: string | null;
  subsector: string | null;
  score_frozen: number;
  score: number;
  rank_frozen: number;
  rank: number;
  /** rank_frozen − rank: positive moved up. */
  move: number;
  status: Status;
}

export interface WhatIfResult {
  exploration: true;
  stored: false;
  notice: string;
  model: WhatIfModel;
  base_version: string;
  is_frozen: boolean;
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
    high_frozen: number;
    high: number;
    high_entered: number;
    high_left: number;
    spearman: number;
  };
  fired: Record<string, number>;
  fired_frozen: Record<string, number>;
  top: RankRow[];
  left: RankRow[];
}

export const WHATIF_MODELS: WhatIfModel[] = ["v3", "v2"];
export const DEFAULT_WHATIF_MODEL: WhatIfModel = "v3";
export const RANK_PATH = "/api/whatif/rank";

export function metaPath(model: WhatIfModel): string {
  return model === DEFAULT_WHATIF_MODEL ? "/api/whatif/meta" : `/api/whatif/meta?model=${model}`;
}

/** The model chosen in the URL: v3 unless ?model=v2. */
export function whatIfModelOf(sp: URLSearchParams): WhatIfModel {
  return sp.get("model") === "v2" ? "v2" : DEFAULT_WHATIF_MODEL;
}

/** Only the knobs a model has: the v3-only ones are dropped for v2. */
function pick(s: Settings): Settings {
  const out: Settings = { weights: { ...s.weights }, thresholds: { ...s.thresholds }, anomaly_weight: s.anomaly_weight };
  if (s.corroboration !== undefined && s.corroboration !== null) out.corroboration = s.corroboration;
  if (s.overall_weight !== undefined && s.overall_weight !== null) out.overall_weight = s.overall_weight;
  return out;
}

/** The frozen model's settings, read from the meta. */
export function frozenSettings(meta: WhatIfMeta): Settings {
  const frozen = meta.presets.find((p) => p.code === meta.model);
  if (frozen) return pick(frozen);
  return pick({
    weights: Object.fromEntries(meta.indicators.map((i) => [i.code, i.weight])),
    thresholds: Object.fromEntries(
      meta.indicators.filter((i) => i.threshold).map((i) => [i.code, i.threshold!.default]),
    ),
    anomaly_weight: meta.anomaly_weight,
    corroboration: meta.corroboration?.default,
    overall_weight: meta.overall_weight?.default,
  });
}

/** A preset's settings, without its code and labels. */
export function presetSettings(p: Preset): Settings {
  return pick(p);
}

const close = (a: number | undefined, b: number | undefined) =>
  a !== undefined && b !== undefined && Math.abs(a - b) < 1e-9;

export function sameSettings(a: Settings, b: Settings): boolean {
  const keys = (x: Record<string, number>, y: Record<string, number>) =>
    new Set([...Object.keys(x), ...Object.keys(y)]);
  for (const k of keys(a.weights, b.weights)) if (!close(a.weights[k], b.weights[k])) return false;
  for (const k of keys(a.thresholds, b.thresholds))
    if (!close(a.thresholds[k], b.thresholds[k])) return false;
  if (!sameOptional(a.corroboration, b.corroboration)) return false;
  if (!sameOptional(a.overall_weight, b.overall_weight)) return false;
  return close(a.anomaly_weight, b.anomaly_weight);
}

const sameOptional = (a: number | undefined, b: number | undefined) =>
  (a === undefined && b === undefined) || close(a, b);

/** Which knobs differ from the reference: indicator codes, plus "anomaly", and for v3
 * "corroboration" and "overall". */
export function changedFrom(s: Settings, ref: Settings): string[] {
  const out = new Set<string>();
  for (const k of Object.keys(ref.weights)) if (!close(s.weights[k], ref.weights[k])) out.add(k);
  for (const k of Object.keys(ref.thresholds))
    if (!close(s.thresholds[k], ref.thresholds[k])) out.add(k);
  if (!close(s.anomaly_weight, ref.anomaly_weight)) out.add("anomaly");
  if (!sameOptional(s.corroboration, ref.corroboration)) out.add("corroboration");
  if (!sameOptional(s.overall_weight, ref.overall_weight)) out.add("overall");
  return [...out];
}

/** The settings of one knob put back to the frozen model, the others kept. */
export function resetOne(s: Settings, ref: Settings, code: string): Settings {
  if (code === "anomaly") return { ...s, anomaly_weight: ref.anomaly_weight };
  if (code === "corroboration") return { ...s, corroboration: ref.corroboration };
  if (code === "overall") return { ...s, overall_weight: ref.overall_weight };
  const thresholds = { ...s.thresholds };
  if (code in ref.thresholds) thresholds[code] = ref.thresholds[code]!;
  return { ...s, weights: { ...s.weights, [code]: ref.weights[code]! }, thresholds };
}

export interface RankBody extends Settings {
  model: WhatIfModel;
}

/** Body for /api/whatif/rank, rounded so slider float noise never reaches the server. */
export function requestBody(s: Settings, model: WhatIfModel = DEFAULT_WHATIF_MODEL): RankBody {
  const r = (v: number) => Math.round(v * 1e6) / 1e6;
  const body: RankBody = {
    model,
    weights: Object.fromEntries(Object.entries(s.weights).map(([k, v]) => [k, r(v)])),
    thresholds: Object.fromEntries(Object.entries(s.thresholds).map(([k, v]) => [k, r(v)])),
    anomaly_weight: r(s.anomaly_weight),
  };
  if (model === "v3") {
    if (s.corroboration !== undefined) body.corroboration = r(s.corroboration);
    if (s.overall_weight !== undefined) body.overall_weight = r(s.overall_weight);
  }
  return body;
}

/** A threshold value in words: "98,5%", "3", "0,10", "0,005". Small steps get 3 decimals. */
export function formatThreshold(v: number, unit: Unit, step?: number): string {
  if (unit === "percent") {
    const pct = Math.round(v * 1000) / 10;
    return `${formatNumber(pct, Number.isInteger(pct) ? 0 : 1)}%`;
  }
  if (unit === "count") return formatNumber(v);
  return formatNumber(v, step !== undefined && step < 0.01 ? 3 : 2);
}

/** v3's corroboration as the factor a further family counts: 1 → "×2". */
export function formatCorroboration(c: number): string {
  return `×${formatNumber(1 + c, 1)}`;
}

/** v3's balance of the two ranks: 0.5 → "50% / 50%" (overall / within the subsector). */
export function formatBalance(overall: number): string {
  const o = Math.round(overall * 100);
  return `${o}% / ${100 - o}%`;
}

export function formatWeight(v: number): string {
  return formatNumber(v, 2);
}

/** How a tender moved: "▲ 12", "▼ 3", "hyri nga #312", "doli në #75", "pa ndryshim". */
export function moveText(r: RankRow, topN: number): string {
  if (r.status === "entered") return `hyri nga #${formatNumber(r.rank_frozen)}`;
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
 * Geometry of the rank-change chart: one line per tender in either top N, from its frozen
 * rank (left) to its new rank (right). Ranks past N sit on one "> N" row, a little below #N.
 */
export function slopeY(rank: number, topN: number, height: number, pad = 10): number {
  const row = rank > topN ? topN + 4 : rank;
  const usable = height - 2 * pad;
  return pad + ((row - 1) / (topN + 3)) * usable;
}
