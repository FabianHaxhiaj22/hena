import type { Origin } from "./api";

export const ORIGIN_LABELS: Record<Origin, string> = {
  real: "Real",
  derived: "E nxjerrë nga dokumenti",
  simulated: "I simuluar",
};

export const ORIGIN_DESCRIPTIONS: Record<Origin, string> = {
  real: "Vlerë publike, e marrë drejtpërdrejt nga burimi dhe e pandryshuar.",
  derived: "Vlerë e llogaritur nga një dokument real; ruhen faqja dhe teksti si provë.",
  simulated: "Vlerë e krijuar artificialisht, vetëm në modalitetin Sandbox me emra anonimë.",
};
