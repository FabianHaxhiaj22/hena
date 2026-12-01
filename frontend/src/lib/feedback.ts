import type { Role, User } from "./api";
import type { TenderItem } from "./platform";

/** Analysts' labels on tenders (human-in-the-loop). Never shown to viewers. */
export type LabelCode = "confirmed" | "false_alarm" | "unclear";

export const LABELS: { code: LabelCode; label: string; short: string }[] = [
  { code: "confirmed", label: "E konfirmuar si e dyshimtë", short: "E konfirmuar" },
  { code: "false_alarm", label: "Alarm i rremë", short: "Alarm i rremë" },
  { code: "unclear", label: "E paqartë", short: "E paqartë" },
];
export const LABEL_BY_CODE = Object.fromEntries(LABELS.map((l) => [l.code, l])) as Record<
  LabelCode,
  (typeof LABELS)[number]
>;

export const FEEDBACK_ROLES: Role[] = ["admin", "analyst"];
export const canLabel = (user: User | null | undefined) => !!user && FEEDBACK_ROLES.includes(user.role);

export const NOTE_MAX = 280;

export interface TenderLabel {
  user: { id: number; name: string };
  label: LabelCode;
  note: string | null;
  model_version: string | null;
  score_at_label: number | null;
  created_at: string;
  updated_at: string;
}

export interface TenderLabels {
  tender_id: number;
  mine: TenderLabel | null;
  others: TenderLabel[];
  note_max: number;
  notice: string;
}

type Counts = Record<LabelCode, number>;
export interface CountBlock extends Counts {
  labelled: number;
}

export interface FeedbackSummary {
  model_version: string | null;
  notice: string;
  totals: {
    labels: number;
    tenders: number;
    labelers: number;
    by_label: Counts;
    by_consensus: Counts;
    scored_tenders: number;
  };
  labelers: { id: number; name: string; labels: number }[];
  by_level: (CountBlock & { code: "larte" | "mesem" | "ulet"; label: string })[];
  top: (CountBlock & { k: number })[];
  separation: {
    auc: number | null;
    n_confirmed: number;
    n_false_alarm: number;
    mean_confirmed: number | null;
    mean_false_alarm: number | null;
  };
  agreement: {
    tenders_multi: number;
    kappa: number | null;
    words: string | null;
    method: "cohen" | "light" | null;
    pairs: {
      a: { id: number; name: string };
      b: { id: number; name: string };
      n: number;
      observed: number;
      kappa: number | null;
      words: string | null;
      few: boolean;
    }[];
  };
}

export interface ReviewItem extends TenderItem {
  distance: number;
  side: "mbi" | "nen";
  n_labels: number;
}

export interface ReviewQueue {
  model_version: string | null;
  threshold: number;
  items: ReviewItem[];
}

export const labelsPath = (tenderId: number) => `/api/tenders/${tenderId}/labels`;
export const EXPORT_PATH = "/api/feedback/export.csv";

/** Share of the labelled tenders that analysts confirmed, among those they settled
 * (confirmed or false alarm). Null when none is settled. */
export function confirmedShare(b: Counts): number | null {
  const settled = b.confirmed + b.false_alarm;
  return settled === 0 ? null : b.confirmed / settled;
}
