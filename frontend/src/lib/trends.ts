/**
 * Institution trends ("Si ka ndryshuar"): the four yearly metrics, the rule that marks an
 * unusual year, and the leaderboard's sparkline. The backend computes the marks
 * (backend/app/explore/trends.py); this file only words and draws them.
 */
import { formatNumber, formatPercent } from "./format";
import type { Ref } from "./platform";

export type MetricCode = "tenders" | "single_bid_share" | "avg_score" | "top1_share";
export type Unit = "count" | "score" | "share";

export interface TrendRule {
  min_tenders: number;
  min_baseline_years: number;
  z: number;
  recent_years: number;
  metrics: { code: MetricCode; label: string; unit: Unit; min_gap: number }[];
}

export interface Usual {
  mean: number;
  sd: number;
  threshold: number;
  years: number;
}

export interface TrendYear {
  year: number;
  tenders: number;
  enough: boolean;
  avg_score: number | null;
  single_bid_share: number | null;
  top1_share: number | null;
  top1: Ref | null;
  jumps: MetricCode[];
  usual: Record<MetricCode, Usual | null>;
}

export interface Jump {
  year: number;
  metric: MetricCode;
}

export interface InstitutionTrends {
  id: number;
  name: string;
  years: TrendYear[];
  recent_from: number | null;
  recent_jumps: Jump[];
  rule: TrendRule;
  model_version: string | null;
}

export interface SparkPoint {
  year: number;
  avg_score: number | null;
  tenders: number;
  enough: boolean;
  jump: boolean;
}

/** How each metric is titled and explained on the page (order of the charts). */
export const METRICS: { code: MetricCode; title: string; description: string; unit: Unit }[] = [
  { code: "tenders", title: "Numri i tenderëve", description: "Sa tenderë shpalli çdo vit.", unit: "count" },
  {
    code: "single_bid_share",
    title: "Me një ofertues",
    description: "Pjesa e tenderëve me vetëm një ofertë.",
    unit: "share",
  },
  {
    code: "avg_score",
    title: "Rreziku mesatar",
    description: "Rezultati mesatar i tenderëve të vitit (0–100).",
    unit: "score",
  },
  {
    code: "top1_share",
    title: "Furnitori kryesor",
    description: "Pjesa e vlerës që mori furnitori më i madh i atij viti.",
    unit: "share",
  },
];

export const METRIC_SHORT: Record<MetricCode, string> = {
  tenders: "tenderë",
  single_bid_share: "një ofertues",
  avg_score: "rreziku",
  top1_share: "furnitori kryesor",
};

/** Fixed scales where the metric has one, so years and institutions compare honestly. */
export const SCALE_TOP: Record<Unit, number | undefined> = { count: undefined, score: 100, share: 1 };

export function formatMetric(unit: Unit, v: number | null | undefined): string {
  if (unit === "share") return formatPercent(v);
  if (unit === "score") return formatNumber(v, 1);
  return formatNumber(v);
}

export function formatTick(unit: Unit, v: number): string {
  return unit === "share" ? formatPercent(v) : formatNumber(v);
}

function gap(unit: Unit, g: number): string {
  if (unit === "share") return `${formatNumber(g * 100)} pikë përqindjeje`;
  if (unit === "score") return `${formatNumber(g)} pikë`;
  return `${formatNumber(g)} tenderë`;
}

/** The rule in one plain sentence (the page's text); the middle words carry the tooltip. */
export const RULE = {
  lead: "Një vit shënohet si",
  term: "i pazakontë",
  rest: "kur një tregues del qartë mbi nivelin e zakonshëm të këtij institucioni në vitet e mëparshme.",
};
export const RULE_SENTENCE = `${RULE.lead} ${RULE.term} ${RULE.rest}`;

/** The technical detail behind the sentence (the tooltip), from the backend's constants. */
export function ruleDetail(rule: TrendRule): string {
  const gaps = rule.metrics.map((m) => `${METRIC_SHORT[m.code]} +${gap(m.unit, m.min_gap)}`).join(", ");
  return (
    `Vetëm vitet me të paktën ${rule.min_tenders} tenderë. Secili krahasohet me vitet e mëparshme ` +
    `të institucionit me të paktën ${rule.min_tenders} tenderë (duhen të paktën ${rule.min_baseline_years}). ` +
    `Shënohet kur vlera kalon mesataren e tyre + ${formatNumber(rule.z)} devijime standarde, ` +
    `dhe të paktën: ${gaps}.`
  );
}

export function greyNote(rule: TrendRule): string {
  return `Vitet me më pak se ${rule.min_tenders} tenderë janë në gri: shfaqen, por nuk krahasohen.`;
}

/** "2024: rreziku, një ofertues" for the leaderboard. */
export function describeJumps(jumps: Jump[]): string {
  const by = new Map<number, string[]>();
  for (const j of jumps) by.set(j.year, [...(by.get(j.year) ?? []), METRIC_SHORT[j.metric]]);
  return [...by.entries()]
    .sort(([a], [b]) => a - b)
    .map(([y, ms]) => `${y}: ${ms.join(", ")}`)
    .join(" · ");
}

/**
 * The sparkline's geometry on a fixed 0–100 scale (the score's own range), so lines of
 * different institutions compare. The line joins only years with enough tenders; the
 * others are grey dots, and years without tenders are left out.
 */
export function sparkGeometry(points: SparkPoint[], width: number, height: number, pad = 3) {
  const n = points.length;
  const x = (i: number) => (n <= 1 ? width / 2 : pad + (i * (width - 2 * pad)) / (n - 1));
  const y = (v: number) => pad + (1 - Math.min(100, Math.max(0, v)) / 100) * (height - 2 * pad);
  const segments: string[] = [];
  let current: string[] = [];
  const dots: { x: number; y: number; year: number; kind: "grey" | "jump" }[] = [];
  points.forEach((p, i) => {
    const has = p.avg_score !== null && p.tenders > 0;
    if (has && p.enough) current.push(`${x(i).toFixed(1)},${y(p.avg_score!).toFixed(1)}`);
    else if (current.length) {
      segments.push(current.join(" "));
      current = [];
    }
    if (has && !p.enough) dots.push({ x: x(i), y: y(p.avg_score!), year: p.year, kind: "grey" });
    if (has && p.enough && p.jump) dots.push({ x: x(i), y: y(p.avg_score!), year: p.year, kind: "jump" });
  });
  if (current.length) segments.push(current.join(" "));
  return { segments, dots, midY: y(50) };
}

/** Words for a screen reader: the first and last years with enough tenders, and the marks. */
export function sparkLabel(points: SparkPoint[]): string {
  const ok = points.filter((p) => p.enough && p.avg_score !== null);
  if (ok.length === 0) return "Rreziku mesatar sipas vitit: asnjë vit me mjaftueshëm tenderë.";
  const first = ok[0]!;
  const last = ok[ok.length - 1]!;
  const marked = points.filter((p) => p.jump).map((p) => p.year);
  return (
    `Rreziku mesatar sipas vitit: ${formatNumber(first.avg_score, 1)} në ${first.year}, ` +
    `${formatNumber(last.avg_score, 1)} në ${last.year}` +
    (marked.length ? `; vit i pazakontë: ${marked.join(", ")}` : "") +
    "."
  );
}
