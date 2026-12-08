import { useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowRight, ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { TableView } from "../components/charts";
import { LevelMeter } from "../components/RiskLevel";
import { Term } from "../components/Term";
import { Button } from "../components/ui/Button";
import { InfoTip } from "../components/ui/Alert";
import { PageHeader, SectionHead } from "../components/ui/Card";
import { cx } from "../components/ui/cx";
import { SkeletonLines } from "../components/ui/Spinner";
import { fallbackReasonText, type FallbackReason, type TenderRef } from "../lib/ai";
import { api } from "../lib/api";
import { formatLek, formatNumber, formatPercent } from "../lib/format";
import { combined, FAMILIES_V3, FAMILY_NAMES, ruleScore, ruleScoreV3 } from "../lib/method";
import { FLAG_GROUP_LABELS, FLAG_SHORT, LEVEL_BY_CODE, type RiskMeta, type TenderDetail } from "../lib/platform";

const MENDELEY_CITATION = {
  authors: "Veljanov, Z. & Fazekas, M.",
  year: "2026",
  title:
    "Public Procurement, Companies, and Contracting Networks: Sources, Structure and Documentation",
  version: "Version 2",
  publisher: "Mendeley Data",
  doi: "10.17632/nfhtfwn5nk.2",
  license: "CC BY-NC-SA 4.0",
  licenseUrl: "https://creativecommons.org/licenses/by-nc-sa/4.0/",
};

/** The tender used to show how a score is built: v3's riskiest one in the dataset, with
 * evidence from three families, so corroboration shows. */
const EXAMPLE_KEY = "SIN-T-004362";

interface LlmStatus {
  mode: "llm" | "rules";
  provider: string | null;
  model: string | null;
  reason: FallbackReason | null;
}

const BY_NC_SA = { name: MENDELEY_CITATION.license, href: MENDELEY_CITATION.licenseUrl };

/** The data Hëna is built from, and how its own data may be shared. */
const SOURCES: {
  kicker: string;
  title: ReactNode;
  meta: ReactNode;
  body: ReactNode;
  license: { name: string; href: string };
  link: { text: string; href: string; internal?: boolean };
}[] = [
  {
    kicker: "Kalibrimi",
    title: MENDELEY_CITATION.title,
    meta: `${MENDELEY_CITATION.authors} (${MENDELEY_CITATION.year}). ${MENDELEY_CITATION.publisher}, ${MENDELEY_CITATION.version}.`,
    body: "Të dhënat për Shqipërinë burojnë nga Agjencia e Prokurimit Publik (app.gov.al). Hëna përdor vetëm statistika të agreguara prej tyre.",
    license: BY_NC_SA,
    link: { text: `doi:${MENDELEY_CITATION.doi}`, href: `https://doi.org/${MENDELEY_CITATION.doi}` },
  },
  {
    kicker: "Ankesat",
    title: "Komisioni i Prokurimit Publik",
    meta: "Ankesat në formatin OCDS, Open Contracting Data Registry.",
    body: "Vetëm statistika të agreguara të ankesave.",
    license: { name: "CC BY 4.0", href: "https://creativecommons.org/licenses/by/4.0/" },
    link: { text: "publikimi 134", href: "https://data.open-contracting.org/en/publication/134" },
  },
  {
    kicker: "Të dhënat e Hënës",
    title: "Tenderët sintetikë dhe eksportet CSV",
    meta: "Nga gjeneratori i Hënës; asnjë subjekt real.",
    body: "Shpërndahen me të njëjtën licencë si burimi i kalibrimit.",
    license: BY_NC_SA,
    link: { text: "Tenderët dhe eksporti", href: "/tenderet", internal: true },
  },
];

const LIMITS: { title: string; body: string }[] = [
  {
    title: "Rotacioni mbetet kryesisht i pagjetur.",
    body: "Testi i ri është i rreptë: te testi i verbër v4 shënoi 6 tenderë, të gjithë rotacione të mbjella, por humbi 20 nga 26.",
  },
  {
    title: "Ofertat e vetme të manipuluara renditen më poshtë.",
    body: "Kur e gjithë prova është në një familje, nuk ka provë të dytë që të vlejë dyfish: në 10% e parë v3 gjen 87% të tyre, v1 100%. Ky është çmimi i zgjedhjes.",
  },
  {
    title: "Të dhëna sintetike.",
    body: "Matjet tregojnë sa mirë gjenden anomalitë që mbollëm vetë, në të dhëna nga gjeneratori ynë. Korrupsioni i vërtetë është më i rrallë, më i larmishëm dhe pa etiketa. Peshat dhe faktori 2 janë të arsyetuara, jo të mësuara.",
  },
  {
    title: "Kontrolli para ngrirjes.",
    body: "Ndryshimet u zgjodhën nga rezultatet e v2 sipas llojit (publike në repo), pa hapur asnjë çelës. Pastaj v3 u ngri, u krijua testi i ri v4 me një farë të re sekrete dhe të tre modelet u vlerësuan një herë. E dinim cilat lloje ishin të dobëta; prandaj raportojmë sipas llojit, edhe ku v3 u përkeqësua.",
  },
];

/* ------------------------------------------------------------------ pipeline */

const STEPS: { n: number; title: string; body: ReactNode; href: string }[] = [
  {
    n: 1,
    title: "Të dhënat",
    body: "4 416 tenderë sintetikë të shëndetësisë, të modeluar sipas statistikave reale 2013–2025.",
    href: "#te-dhenat",
  },
  {
    n: 2,
    title: "Treguesit",
    body: "11 rregulla të thjeshta, p.sh. «vetëm një ofertues» ose «afat shumë i shkurtër».",
    href: "#shembulli",
  },
  {
    n: 3,
    title: "Modeli",
    body: (
      <>
        Treguesit bashkohen sipas familjeve: dy familje të pavarura vlejnë më shumë se një. Një detektor
        anomalish (<Term t="Isolation Forest" />) shton 10%.
      </>
    ),
    href: "#shembulli",
  },
  {
    n: 4,
    title: "Rezultati",
    body: "Renditje 0–100 mes të gjithë tenderëve dhe brenda nënsektorit, me nivel dhe me arsyet.",
    href: "#nivelet",
  },
];

function Pipeline() {
  return (
    <ol className="grid gap-3 md:grid-cols-[1fr_auto_1fr_auto_1fr_auto_1fr] md:items-stretch" aria-label="Hapat e analizës">
      {STEPS.map((s, i) => (
        <li key={s.n} className="contents">
          <a
            href={s.href}
            className="group flex flex-col gap-2 border-t-[3px] border-rule bg-surface p-5 hover:bg-surface-2"
          >
            <span className="text-5xl leading-none font-extrabold tracking-tight text-muted group-hover:text-text">
              {s.n}
            </span>
            <span className="text-xl font-bold">{s.title}</span>
            <span className="font-serif text-base text-muted">{s.body}</span>
          </a>
          {i < STEPS.length - 1 && (
            <span className="flex items-center justify-center text-muted" aria-hidden="true">
              <ArrowRight className="hidden size-6 md:block" />
              <ArrowDown className="size-5 md:hidden" />
            </span>
          )}
        </li>
      ))}
    </ol>
  );
}

/* ----------------------------------------------------------- interactive example */

const FAMILY_OF_CODE: Record<string, string> = Object.fromEntries(
  Object.entries(FAMILIES_V3).flatMap(([f, codes]) => codes.map((c) => [c, f])),
);

const EX_STEPS = ["Faktet", "Treguesit", "Bashkimi", "Renditja"] as const;

function Example({ meta }: { meta: RiskMeta | undefined }) {
  const ref = useQuery({
    queryKey: ["tender-lookup", EXAMPLE_KEY],
    queryFn: () => api<TenderRef>(`/api/tenders/lookup?key=${EXAMPLE_KEY}`),
    retry: false,
  });
  const q = useQuery({
    queryKey: ["tender", String(ref.data?.id)],
    queryFn: () => api<TenderDetail>(`/api/tenders/${ref.data!.id}`),
    enabled: ref.data !== undefined,
  });
  const [step, setStep] = useState(0);
  const [on, setOn] = useState<Record<string, boolean> | null>(null);

  if (ref.isError) return <p className="text-base text-muted">Shembulli nuk është në këtë bazë të dhënash.</p>;
  if (!q.data)
    return (
      <SkeletonLines lines={5} label="Duke ngarkuar shembullin…" className="max-w-measure py-6" />
    );

  const d = q.data;
  const t = d.tender;
  const r = d.risk;
  if (!r) return <p className="text-base text-muted">Modeli i rrezikut nuk është llogaritur ende.</p>;
  const weight = (code: string) =>
    d.flags.find((f) => f.code === code)?.weight ?? meta?.weights?.[code] ?? 0;
  // Ticked indicators: the real ones at first; the reader can switch any on or off.
  const ticked = on ?? Object.fromEntries(d.flags.map((f) => [f.code, f.triggered]));
  const strength = (code: string) => {
    const f = d.flags.find((x) => x.code === code)!;
    return f.triggered ? f.strength : 1;
  };
  const items = d.flags
    .filter((f) => ticked[f.code])
    .map((f) => ({ code: f.code, weight: weight(f.code), strength: strength(f.code) }));
  const v3 = d.model === "v3";
  const v3parts = ruleScoreV3(items);
  const rule = v3 ? v3parts.rule : ruleScore(items);
  const anomaly = r.anomaly_component ?? 0;
  const total = combined(rule, anomaly);
  const original = d.flags.every((f) => ticked[f.code] === f.triggered);
  const level = LEVEL_BY_CODE[r.level];

  return (
    <div className="grid gap-8 lg:grid-cols-[18rem_minmax(0,1fr)]">
      <div className="space-y-4">
        <div className="border-t-2 border-rule pt-3">
          <p className="text-sm font-semibold text-muted">Shembulli · {t.key}</p>
          <p className="text-2xl font-extrabold tracking-tight">{t.title}</p>
          <p className="font-serif text-base text-muted">
            {t.institution?.name} → {t.winner?.name}
          </p>
          <Link to={`/tenderet/${t.id}`} className="link mt-1 inline-block text-base font-semibold">
            Faqja e tenderit
          </Link>
        </div>
        <ol className="space-y-1" aria-label="Hapat e shembullit">
          {EX_STEPS.map((s, i) => (
            <li key={s}>
              <button
                type="button"
                onClick={() => setStep(i)}
                aria-current={step === i ? "step" : undefined}
                className={cx(
                  "flex w-full items-center gap-3 border-l-4 px-3 py-2 text-left text-base",
                  step === i ? "border-rule bg-surface font-bold" : "border-transparent text-muted hover:text-text",
                )}
              >
                <span className="w-5 font-extrabold">{i + 1}</span>
                {s}
              </button>
            </li>
          ))}
        </ol>
      </div>

      <div className="min-h-[22rem] border border-border bg-surface p-5 sm:p-7" aria-live="polite">
        {step === 0 && (
          <div className="space-y-4">
            <h3 className="text-xl font-bold">Hapi 1. Çfarë dimë për tenderin</h3>
            <dl className="grid gap-x-8 gap-y-3 sm:grid-cols-2">
              {[
                ["Ofertues", formatNumber(t.num_bidders)],
                ["Oferta fituese", formatLek(t.value)],
                [<Term key="f" t="fondi limit">Fondi limit</Term>, formatLek(t.ceiling)],
                ["Oferta / fondi", formatPercent(t.bid_ratio, 1)],
                ["Procedura", t.procedure],
                ["Nënsektori", d.subsector.rules?.name],
              ].map(([k, v], i) => (
                <div key={i} className="border-t border-border pt-2">
                  <dt className="text-sm text-muted">{k}</dt>
                  <dd className="text-lg font-semibold">{v ?? "—"}</dd>
                </div>
              ))}
            </dl>
            <p className="font-serif text-base text-muted">
              Këto vijnë drejtpërdrejt nga të dhënat e tenderit, të ofertave dhe të ankesave.
            </p>
          </div>
        )}

        {step === 1 && (
          <div className="space-y-4">
            <h3 className="text-xl font-bold">Hapi 2. Cilët tregues ndizen</h3>
            <p className="font-serif text-base text-muted">
              Çdo tregues ka një <strong>peshë</strong> dhe një <strong>forcë</strong> 0–1. Ndizni ose fikni
              treguesit për të parë si ndryshon vlera.
            </p>
            <ul className="divide-y divide-border border-y border-border">
              {d.flags.map((f) => {
                const active = ticked[f.code];
                const w = weight(f.code);
                const s = strength(f.code);
                return (
                  <li key={f.code}>
                    <label className="flex cursor-pointer items-center gap-3 py-2 text-base">
                      <input
                        type="checkbox"
                        className="size-4 accent-[var(--c-text)]"
                        checked={active}
                        onChange={() => setOn({ ...ticked, [f.code]: !active })}
                      />
                      <span className={cx("min-w-0 flex-1", active ? "font-semibold" : "text-muted")}>
                        {active && <span className="mr-2 inline-block size-[7px] bg-risk align-middle" aria-hidden="true" />}
                        {FLAG_SHORT[f.code] ?? f.label}
                        {f.triggered && <span className="ml-2 text-sm font-normal text-muted">(u ndez në të vërtetë)</span>}
                      </span>
                      <span className="shrink-0 text-sm text-muted">
                        pesha {formatNumber(w, 2)}
                        {active ? ` × forca ${formatNumber(s, 2)}` : ""}
                      </span>
                    </label>
                  </li>
                );
              })}
            </ul>
            <ValueBar label="Vlera e treguesve" value={rule} />
            {!original && (
              <button type="button" className="link text-base font-semibold" onClick={() => setOn(null)}>
                Kthe treguesit e vërtetë
              </button>
            )}
          </div>
        )}

        {step === 2 && (
          <div className="space-y-5">
            <h3 className="text-xl font-bold">Hapi 3. Bashkimi në një vlerë</h3>
            {v3 ? (
              <p className="font-serif text-base text-muted">
                Treguesit e një familjeje (i njëjti mekanizëm) mblidhen si prova të pavarura (<Term t="noisy-OR" />
                ). Kur edhe një familje tjetër e pavarur tregon këtë tender, prova e saj vlen dyfish. Konteksti i
                blerësit shtohet një herë. Pastaj modeli i anomalive shton 10%.
              </p>
            ) : (
              <p className="font-serif text-base text-muted">
                Treguesit bashkohen si prova të pavarura (<Term t="noisy-OR" />): secili shton rrezik, por çdo
                tregues i ri shton pak më pak. Pastaj modeli i anomalive shton 10%.
              </p>
            )}
            <div className="space-y-2 overflow-x-auto bg-surface-2 p-4 font-mono text-sm">
              {v3 ? (
                <>
                  {v3parts.families.map((f) => (
                    <p key={f.family}>
                      {FAMILY_NAMES[f.family] ?? f.family}: {formatNumber(f.evidence, 3)}
                      {f.multiplier > 1 ? ` × ${formatNumber(f.multiplier, 0)} (provë e pavarur)` : ""}
                    </p>
                  ))}
                  <p>treguesit = 1 − e^(−shuma) = {formatNumber(rule, 3)}</p>
                </>
              ) : (
                <p>treguesit = 1 − Π(1 − peshë × forcë) = {formatNumber(rule, 3)}</p>
              )}
              <p>
                vlera = 0,9 × {formatNumber(rule, 3)} + 0,1 × {formatNumber(anomaly, 3)} ={" "}
                <strong>{formatNumber(total, 3)}</strong>
              </p>
            </div>
            <ValueBar label="Treguesit (90%)" value={0.9 * rule} max={1} />
            <ValueBar label={<>Anomalia (10%, <Term t="Isolation Forest" />)</>} value={0.1 * anomaly} max={1} soft />
            {original && r.rule_component !== null && (
              <p className="text-sm text-muted">
                E njëjtë me vlerën e ruajtur nga modeli: treguesit {formatNumber(r.rule_component, 3)}.
              </p>
            )}
          </div>
        )}

        {step === 3 && (
          <div className="space-y-5">
            <h3 className="text-xl font-bold">
              {v3 ? "Hapi 4. Renditja" : "Hapi 4. Renditja brenda nënsektorit"}
            </h3>
            {v3 ? (
              <p className="font-serif text-base text-muted">
                Vlera renditet dy herë: mes të gjithë tenderëve dhe brenda nënsektorit «{d.subsector.rules?.name}».
                Rezultati është gjysmë për gjysmë i dy renditjeve, si përqindje e tenderëve më poshtë.
              </p>
            ) : (
              <p className="font-serif text-base text-muted">
                Vlera krahasohet me të gjithë tenderët e nënsektorit «{d.subsector.rules?.name}». Rezultati është
                përqindja e tenderëve që kanë vlerë më të ulët.
              </p>
            )}
            {original ? (
              <>
                <div className="flex flex-wrap items-baseline gap-x-4 gap-y-2">
                  <span className="text-5xl font-extrabold tracking-tight">{formatNumber(r.score, 0)}</span>
                  <span className="text-lg text-muted">/ 100</span>
                  <span className={cx("inline-flex items-center gap-2 text-xl font-extrabold", level.text)}>
                    <LevelMeter level={r.level} /> Rrezik {level.label}
                  </span>
                </div>
                <ScaleBands score={r.score} />
              </>
            ) : (
              <p className="border-l-4 border-rule bg-surface-2 px-4 py-3 text-base">
                Me treguesit që zgjodhët vlera është {formatNumber(total, 3)}. Për renditjen duhen të gjithë
                tenderët, ndaj këtu tregohet vetëm për treguesit e vërtetë.{" "}
                <button type="button" className="link font-semibold" onClick={() => setOn(null)}>
                  Kthe treguesit e vërtetë
                </button>
              </p>
            )}
          </div>
        )}

        <div className="mt-8 flex justify-between gap-3 border-t border-border pt-4">
          <Button variant="secondary" size="sm" disabled={step === 0} onClick={() => setStep(step - 1)}>
            <ChevronLeft className="size-4" aria-hidden="true" /> Mbrapa
          </Button>
          <span className="self-center text-sm text-muted">
            Hapi {step + 1} nga {EX_STEPS.length}
          </span>
          <Button size="sm" disabled={step === EX_STEPS.length - 1} onClick={() => setStep(step + 1)}>
            Para <ChevronRight className="size-4" aria-hidden="true" />
          </Button>
        </div>
      </div>
    </div>
  );
}

function ValueBar({ label, value, max = 1, soft }: { label: ReactNode; value: number; max?: number; soft?: boolean }) {
  return (
    <div>
      <div className="flex justify-between text-base">
        <span>{label}</span>
        <span className="font-bold">{formatNumber(value, 3)}</span>
      </div>
      <div className="mt-1 h-3 bg-track">
        <div
          className={cx("h-3 transition-[width] duration-300", soft ? "bg-chart-soft" : "bg-chart")}
          style={{ width: `${Math.min(100, (value / max) * 100)}%` }}
        />
      </div>
    </div>
  );
}

/** The 0–100 scale with the three level bands and, optionally, a marker. */
function ScaleBands({ score }: { score?: number }) {
  const bands = [
    { code: "ulet" as const, from: 0, to: 70, note: "70% e tenderëve" },
    { code: "mesem" as const, from: 70, to: 90, note: "20%" },
    { code: "larte" as const, from: 90, to: 100, note: "10%" },
  ];
  return (
    <div className="space-y-2">
      <div className="relative flex h-10">
        {bands.map((b) => {
          const l = LEVEL_BY_CODE[b.code];
          return (
            <div
              key={b.code}
              className={cx("border-r-2 border-surface", l.bar)}
              style={{ width: `${b.to - b.from}%` }}
              title={l.label}
            />
          );
        })}
        {score !== undefined && (
          <div className="absolute -top-2 -bottom-2 w-1 bg-text" style={{ left: `calc(${score}% - 2px)` }} aria-hidden="true" />
        )}
      </div>
      <div className="relative h-5 text-sm text-muted">
        {[0, 70, 90, 100].map((v) => (
          <span key={v} className="absolute -translate-x-1/2" style={{ left: `${v}%` }}>
            {v}
          </span>
        ))}
      </div>
      <ul className="grid gap-2 text-base sm:flex sm:flex-wrap sm:justify-between sm:gap-x-8">
        {bands.map((b) => {
          const l = LEVEL_BY_CODE[b.code];
          return (
            <li key={b.code} className="flex items-center gap-2">
              <span className={cx("inline-flex items-center gap-1.5 font-bold", l.text)}>
                <LevelMeter level={b.code} /> {l.label}
              </span>
              <span className="text-muted">
                {b.code === "ulet" ? "< 70" : b.code === "mesem" ? "70–89" : "≥ 90"} · {b.note}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/* ------------------------------------------------------------- benchmark charts */

interface Row {
  label: ReactNode;
  /** One value per series. AUC is 0–1, the rest are shares. */
  values: number[];
  auc?: boolean;
}

/** Light to dark: the last series is the one in use. */
const SERIES_FILL = ["bg-border", "bg-chart-soft", "bg-chart"];

function SeriesChart({
  title,
  note,
  series,
  rows,
}: {
  title: ReactNode;
  note?: ReactNode;
  series: string[];
  rows: Row[];
}) {
  const fills = SERIES_FILL.slice(-series.length);
  const fmt = (r: Row, v: number) =>
    r.auc ? formatNumber(v, 2) : formatPercent(v, Number.isInteger(Math.round(v * 1000) / 10) ? 0 : 1);
  return (
    <figure className="space-y-4">
      <figcaption>
        <p className="text-xl font-bold tracking-tight">{title}</p>
        <p className="mt-1 flex flex-wrap gap-x-4 text-sm text-muted">
          {series.map((name, k) => (
            <span key={name} className="inline-flex items-center gap-1.5">
              <span className={cx("inline-block size-3", fills[k])} aria-hidden="true" /> {name}
            </span>
          ))}
        </p>
      </figcaption>
      <ul className="space-y-4">
        {rows.map((r, i) => (
          <li key={i}>
            <p className="text-base">{r.label}</p>
            {r.values.map((v, k) => (
              <div key={series[k]} className="mt-1 flex items-center gap-3">
                <div className="h-3.5 flex-1 bg-track">
                  <div data-reveal="x" className={cx("h-3.5 origin-left", fills[k])} style={{ width: `${v * 100}%` }} />
                </div>
                <span className={cx("w-16 shrink-0 text-right text-sm", k === series.length - 1 ? "font-bold" : "font-semibold text-muted")}>
                  <span className="sr-only">{series[k]}: </span>
                  {fmt(r, v)}
                </span>
              </div>
            ))}
          </li>
        ))}
      </ul>
      {note && <div className="font-serif text-base text-muted">{note}</div>}
      <TableView head={["", ...series]} rows={rows.map((r) => [r.label, ...r.values.map((v) => fmt(r, v))])} />
    </figure>
  );
}

/* ------------------------------------------------------------------ details */

/**
 * A technical section that opens on click. The explanation keeps its reading width. With an
 * aside (a table or a list), the two sit side by side from xl (1280 px) and stack below it, so
 * the right half of a wide screen is never left empty. `wide` lets the children use the whole
 * row (items laid out across it).
 */
function More({
  title,
  children,
  aside,
  wide = false,
  id,
}: {
  title: string;
  children: ReactNode;
  aside?: ReactNode;
  wide?: boolean;
  id?: string;
}) {
  return (
    <details id={id} className="group scroll-mt-24 border-t-2 border-rule">
      <summary className="flex cursor-pointer items-center justify-between gap-4 py-4 text-xl font-bold tracking-tight hover:text-muted">
        {title}
        <Plus className="size-5 shrink-0 transition-transform group-open:rotate-45" aria-hidden="true" />
      </summary>
      <div
        data-testid="more-body"
        className={cx("pb-8", aside !== undefined && "grid gap-8 xl:grid-cols-[minmax(0,38rem)_minmax(0,1fr)] xl:gap-14 2xl:grid-cols-[auto_minmax(0,1fr)] 2xl:gap-20")}
      >
        <div className={cx("space-y-3 font-serif text-lg leading-relaxed", !wide && "max-w-measure")}>{children}</div>
        {aside && <div className="min-w-0 space-y-3 xl:pt-1">{aside}</div>}
      </div>
    </details>
  );
}

/**
 * Short named points as a ruled list: the right-hand side of a technical section. From 3xl
 * (1792 px) the right side is wide enough for the points to sit as columns, so no line runs
 * past the reading width.
 */
function Points({ label, items }: { label: string; items: { title: ReactNode; body: ReactNode }[] }) {
  return (
    <ul className="grid border-b border-border 3xl:grid-cols-3 3xl:gap-x-10 3xl:border-b-0" aria-label={label}>
      {items.map((it, i) => (
        <li key={i} className="border-t border-border py-3">
          <p className="text-base font-bold">{it.title}</p>
          <p className="mt-0.5 max-w-measure font-serif text-base leading-relaxed text-muted">{it.body}</p>
        </li>
      ))}
    </ul>
  );
}

function Table({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  return (
    <div className="overflow-x-auto border-t border-rule font-sans">
      <table className="w-full text-left text-base">
        <thead className="text-sm text-muted">
          <tr className="border-b border-border">
            {head.map((h, i) => (
              <th key={h} className={cx("py-2 pr-3 font-semibold", i > 0 && "text-right")}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((c, j) => (
                <td key={j} className={cx("py-1.5 pr-3", j > 0 && "text-right")}>
                  {c}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function MethodologyPage() {
  const meta = useQuery({
    queryKey: ["risk-meta"],
    queryFn: () => api<RiskMeta>("/api/risk/meta"),
    staleTime: 5 * 60_000,
  });
  const llm = useQuery({
    queryKey: ["llm-status"],
    queryFn: () => api<LlmStatus>("/api/llm/status"),
  });
  const w = meta.data?.weights;

  return (
    <div className="space-y-16">
      <PageHeader title="Metodologjia" kicker="Si funksionon Hëna">
        Sinjale rreziku, jo provë korrupsioni.
      </PageHeader>

      <Pipeline />

      <section id="te-dhenat" className="scroll-mt-24">
        <SectionHead title="Të dhënat janë sintetike" />
        <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <p className="max-w-measure font-serif text-lg leading-relaxed">
            Të gjitha të dhënat në Hëna janë sintetike: spitalet, kompanitë, NIPT-et dhe tenderët janë të krijuar dhe
            nuk përkojnë me asnjë subjekt real. I modeluam vetëm me statistika përmbledhëse të prokurimeve të
            shëndetësisë 2013–2025, jo me regjistra realë.
          </p>
          <p className="max-w-measure font-serif text-lg leading-relaxed text-muted">
            Për të testuar modelet, futëm anomali të fshehura (p.sh. fitues i përsëritur, rotacion, konkurrencë e
            rreme). Çelësi i tyre ruhet veçmas: as aplikacioni as modeli nuk e lexojnë.
          </p>
        </div>
      </section>

      <section id="shembulli" className="scroll-mt-24">
        <SectionHead
          title="Si ndërtohet një rezultat"
          description="Një tender i vërtetë, hap pas hapi."
        />
        <Example meta={meta.data} />
      </section>

      <section id="nivelet" className="scroll-mt-24">
        <SectionHead
          title="Tre nivele"
          description="Niveli thotë «më i rrezikshëm se të ngjashmit», jo «i korruptuar»."
        />
        <ScaleBands />
      </section>

      <section id="matjet" className="scroll-mt-24">
        <SectionHead
          title="Sa mirë funksionon"
          description={
            <>
              Testi i fundit (v4): 4 391 tenderë të rinj, 243 me anomali të fshehura.{" "}
              <InfoTip text="Modelet u ngrinë para testit. Çelësi i anomalive u lexua një herë, në fund." />
            </>
          }
        />
        <div className="grid gap-12 lg:grid-cols-3">
          <SeriesChart
            title="Modeli i rrezikut"
            series={["v1", "v2", "v3 (në përdorim)"]}
            rows={[
              { label: "Saktësia në 50 të parët", values: [0.66, 0.64, 0.82] },
              { label: "Saktësia në 200 të parët", values: [0.34, 0.39, 0.57] },
              { label: "Anomali të gjetura në 10% e parë", values: [0.44, 0.47, 0.64] },
              { label: <><Term t="AUC" /> (0–1)</>, values: [0.791, 0.873, 0.914], auc: true },
            ]}
            note="v3 është më i miri në çdo matje. Por rotacioni mbetet kryesisht i pagjetur (6 nga 26), dhe ofertat e vetme të manipuluara renditen më poshtë se te v1."
          />
          <SeriesChart
            title="Nënsektori i tenderit"
            series={["Rregullat", "Klasifikuesi"]}
            rows={[
              { label: "Shabllone të paparë (1 160 tituj)", values: [0.67, 0.508] },
              { label: "Shabllone të njohur", values: [0.594, 0.999] },
            ]}
            note={
              <>
                Klasifikuesi (<Term t="TF-IDF" />) mëson shabllonet, jo nënsektorin. Prandaj modeli përdor rregullat.
              </>
            }
          />
          <SeriesChart
            title="Leximi i 300 dokumenteve"
            series={["Rregullat", "Gemini"]}
            rows={[
              { label: "Sasia dhe çmimi për njësi", values: [0.83, 0.99] },
              { label: "… me formulime të reja", values: [0.687, 0.994] },
              { label: <>Kërkesa për një markë: <Term t="saktësia" /></>, values: [0.619, 1] },
              { label: <>Kërkesa për një markë: <Term t="recall" /></>, values: [0.75, 0.988] },
            ]}
            note="Gemini lexon shumë më mirë; kur nuk ka çelës ose thirrja dështon, përdoren rregullat."
          />
        </div>
      </section>

      <section id="detajet" className="scroll-mt-24">
        <SectionHead title="Detajet teknike" description="Formulat, pragjet dhe versionet." />
        <div>
          <More
            title="Modeli i rrezikut v3: formula dhe peshat"
            id="modeli"
            aside={
              meta.data ? (
                <Table
                  head={["Treguesi", "Familja", "Pesha"]}
                  rows={meta.data.flags.map((f) => [
                    f.label,
                    FAMILY_NAMES[FAMILY_OF_CODE[f.code] ?? ""] ?? FLAG_GROUP_LABELS[f.group],
                    w ? formatNumber(w[f.code], 2) : "—",
                  ])}
                />
              ) : (
                <SkeletonLines lines={6} label="Duke ngarkuar peshat…" />
              )
            }
          >
            <p>
              Modeli është i ngrirë
              {meta.data?.model_version && (
                <>
                  {" "}
                  (versioni <code className="font-mono text-base">{meta.data.model_version}</code>)
                </>
              )}
              : kodi dhe pragjet nuk ndryshojnë pas vlerësimit. Ai mban 11 treguesit e v2 dhe ndryshon tri gjëra.
            </p>
            <ul className="list-disc space-y-1 pl-6">
              <li>
                <strong>Familjet e provave.</strong> Treguesit e të njëjtit mekanizëm (p.sh. një ofertues dhe oferta
                afër fondit) bashkohen me <Term t="noisy-OR" />, si te v2. Kur dy familje të pavarura tregojnë të
                njëjtin tender, prova e dytë vlen dyfish: dy shpjegime të pafajshme njëherësh janë më pak të
                mundshme. Konteksti i blerësit shtohet një herë dhe nuk vlen si provë e dytë.
              </li>
              <li>
                <strong>Rotacioni</strong> gjykohet me grafin 1.3: një grup i vogël kompanish fiton me radhë te i
                njëjti blerës më rregullisht se rastësia (test i saktë, i korrigjuar për shumë teste).
              </li>
              <li>
                <strong>Rezultati</strong> = përqindëshi i gjysmës së renditjes mes të gjithë tenderëve dhe gjysmës
                së renditjes brenda nënsektorit, i vlerës 0,9 × treguesit + 0,1 × anomalia (
                <Term t="Isolation Forest" />, e shpjeguar me <Term t="SHAP" />
                ).
              </li>
            </ul>
            <p className="text-base text-muted">
              Pragjet vijnë nga statistikat reale të kalibrimit (p.sh. fitues i përsëritur nga 21%, mediana reale,
              deri në 64%), nga standarde të botuara (<Term t="HHI" /> &gt; 0,25 «shumë i përqendruar», udhëzimet e
              OECD) ose nga arsyetimi i shkruar në kod. Asnjë prag nuk u zgjodh duke parë rezultatet e matjeve.
              Te faqja <Link to="/eksploro" className="link">Eksploro modelin</Link> mund t'i lëvizni këto pesha e
              pragje, përforcimin dhe ekuilibrin e dy renditjeve, pa ndryshuar modelin.
            </p>
          </More>
          <More title="Kufizimet e modelit v3" id="kufizimet" wide>
            <ol className="grid gap-x-10 gap-y-6 md:grid-cols-2 4xl:grid-cols-4" aria-label="Kufizimet e modelit v3">
              {LIMITS.map((l, i) => (
                <li key={i} className="border-t border-border pt-3 text-base">
                  <p className="font-sans font-bold">{l.title}</p>
                  <p className="mt-1 max-w-measure">{l.body}</p>
                </li>
              ))}
            </ol>
          </More>
          <More
            title="Rrjeti i kompanive"
            aside={
              <Points
                label="Treguesit nga rrjeti"
                items={[
                  {
                    title: "Rotacioni (grafi 1.3, për v3)",
                    body: "Një grup i vogël kompanish fiton me radhë te i njëjti institucion më rregullisht se rastësia, me oferta mbuluese si provë shtesë. Testi është i rreptë: shënon pak, por rrallë gabim.",
                  },
                  {
                    title: "Pronari i përbashkët",
                    body: "Dy ofertues të të njëjtit tender kanë një pronar të përbashkët. Kodet e pronarëve nuk shfaqen kurrë.",
                  },
                  {
                    title: "Përqendrimi",
                    body: (
                      <>
                        <Term t="HHI" /> i shpenzimeve të institucionit, për institucione me ≥ 10 tenderë.
                      </>
                    ),
                  },
                ]}
              />
            }
          >
            <p>
              Institucionet dhe kompanitë janë nyje; një vijë lidh një institucion me një kompani që ka fituar te ai.
              Grupet gjenden me metodën <Term t="Louvain" />. Prej rrjetit vijnë tre tregues.
            </p>
            {meta.data?.graph_version && (
              <p className="text-base text-muted">
                Versioni i grafit: <code className="font-mono">{meta.data.graph_version}</code>
              </p>
            )}
          </More>
          <More
            title="Dokumentet, modeli gjuhësor dhe «Ma shpjego»"
            aside={
              <Points
                label="Si lexohen dokumentet"
                items={[
                  {
                    title: (
                      <>
                        Gemini (<Term t="LLM" />)
                      </>
                    ),
                    body: "Përgjigjet në JSON dhe kopjon provën nga dokumenti. Kodi mban vetëm atë që gjendet fjalë për fjalë në tekst.",
                  },
                  {
                    title: "Rezerva",
                    body: "Pa çelës API, ose kur thirrja dështon, përdoren rregullat dhe arsyeja shfaqet.",
                  },
                  {
                    title: "«Ma shpjego»",
                    body: "Shkruhet vetëm nga faktet e tenderit. Përgjigja refuzohet nëse ka një numër ose një emër të përveçëm që nuk është te faktet; fjalët e zakonshme (p.sh. «Spitali») dhe trajtat e emrave («Spitalin») lejohen. Shënimi «jo provë korrupsioni» shtohet nga kodi.",
                  },
                ]}
              />
            }
          >
            <p>
              Për 300 tenderë furnizimi ka dokumente sintetike. Prej tyre nxirret sasia (dhe çmimi për njësi) dhe
              kërkesat që duken të shkruara për një markë.
            </p>
            {llm.data && (
              <p className="bg-surface-2 px-4 py-3 font-sans text-base">
                Tani:{" "}
                {llm.data.mode === "llm"
                  ? `modeli gjuhësor është aktiv (${llm.data.provider}, ${llm.data.model}).`
                  : `përdoren rregullat dhe shabllonet${llm.data.reason ? ` (${fallbackReasonText(llm.data.reason)})` : ""}.`}{" "}
                Vetëm dokumente sintetike i dërgohen ofruesit.
              </p>
            )}
          </More>
        </div>
      </section>

      <section id="burimet" className="scroll-mt-24">
        <SectionHead title="Burimet dhe licenca" as="h3" thin />
        <ul className="grid gap-4 md:grid-cols-3" aria-label="Burimet">
          {SOURCES.map((src) => (
            <li key={src.kicker} className="flex flex-col gap-2 border-t-2 border-rule bg-surface p-5">
              <p className="text-sm font-semibold text-muted">{src.kicker}</p>
              <p className="text-lg leading-snug font-bold">{src.title}</p>
              <p className="text-sm text-muted">{src.meta}</p>
              <p className="font-serif text-base text-muted">{src.body}</p>
              <dl className="mt-auto grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 border-t border-border pt-3 text-sm">
                <dt className="text-muted">Licenca</dt>
                <dd>
                  <a className="link font-semibold" href={src.license.href} target="_blank" rel="noreferrer">
                    {src.license.name}
                  </a>
                </dd>
                <dt className="text-muted">Lidhja</dt>
                <dd className="min-w-0 break-words">
                  {src.link.internal ? (
                    <Link className="link font-semibold" to={src.link.href}>
                      {src.link.text}
                    </Link>
                  ) : (
                    <a className="link font-semibold" href={src.link.href} target="_blank" rel="noreferrer">
                      {src.link.text}
                    </a>
                  )}
                </dd>
              </dl>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
