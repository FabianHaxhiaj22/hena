import { useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowRight, ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link } from "react-router";
import { TableView } from "../components/charts";
import { LevelMeter } from "../components/RiskLevel";
import { Term } from "../components/Term";
import { Button } from "../components/ui/Button";
import { PageHeader, SectionHead } from "../components/ui/Card";
import { cx } from "../components/ui/cx";
import { Spinner } from "../components/ui/Spinner";
import type { TenderRef } from "../lib/ai";
import { api } from "../lib/api";
import { formatLek, formatNumber, formatPercent } from "../lib/format";
import { ruleScore, combined } from "../lib/method";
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

/** The tender used to show how a score is built (the riskiest one in the dataset). */
const EXAMPLE_KEY = "SIN-T-000756";

interface LlmStatus {
  mode: "llm" | "rules";
  provider: string | null;
  model: string | null;
  reason: string | null;
}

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
        Treguesit bashkohen në një vlerë; një detektor anomalish (<Term t="Isolation Forest" />) shton 10%.
      </>
    ),
    href: "#shembulli",
  },
  {
    n: 4,
    title: "Rezultati",
    body: "Renditje 0–100 brenda nënsektorit, me nivel dhe me arsyet.",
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
      <div className="flex items-center gap-3 py-10 text-muted">
        <Spinner /> Duke ngarkuar shembullin…
      </div>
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
    .map((f) => ({ weight: weight(f.code), strength: strength(f.code) }));
  const rule = ruleScore(items);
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
            <p className="font-serif text-base text-muted">
              Treguesit bashkohen si prova të pavarura (<Term t="noisy-OR" />): secili shton rrezik, por çdo tregues
              i ri shton pak më pak. Pastaj modeli i anomalive shton 10%.
            </p>
            <div className="space-y-2 overflow-x-auto bg-surface-2 p-4 font-mono text-sm">
              <p>treguesit = 1 − Π(1 − peshë × forcë) = {formatNumber(rule, 3)}</p>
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
            <h3 className="text-xl font-bold">Hapi 4. Renditja brenda nënsektorit</h3>
            <p className="font-serif text-base text-muted">
              Vlera krahasohet me të gjithë tenderët e nënsektorit «{d.subsector.rules?.name}». Rezultati është
              përqindja e tenderëve që kanë vlerë më të ulët.
            </p>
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
                tenderët e nënsektorit, ndaj këtu tregohet vetëm për treguesit e vërtetë.{" "}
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
      <ul className="grid gap-2 text-base sm:grid-cols-3">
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

interface Pair {
  label: ReactNode;
  a: number;
  b: number;
  /** AUC is 0–1, the rest are shares. */
  auc?: boolean;
}

function PairChart({ title, note, a, b, rows }: { title: ReactNode; note?: ReactNode; a: string; b: string; rows: Pair[] }) {
  const fmt = (r: Pair, v: number) =>
    r.auc ? formatNumber(v, 2) : formatPercent(v, Number.isInteger(Math.round(v * 1000) / 10) ? 0 : 1);
  return (
    <figure className="space-y-4">
      <figcaption>
        <p className="text-xl font-bold tracking-tight">{title}</p>
        <p className="mt-1 flex flex-wrap gap-x-4 text-sm text-muted">
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block size-3 bg-chart-soft" aria-hidden="true" /> {a}
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="inline-block size-3 bg-chart" aria-hidden="true" /> {b}
          </span>
        </p>
      </figcaption>
      <ul className="space-y-4">
        {rows.map((r, i) => (
          <li key={i}>
            <p className="text-base">{r.label}</p>
            {[
              [a, r.a, "bg-chart-soft"],
              [b, r.b, "bg-chart"],
            ].map(([name, v, cls]) => (
              <div key={name as string} className="mt-1 flex items-center gap-3">
                <div className="h-3.5 flex-1 bg-track">
                  <div data-reveal="x" className={cx("h-3.5 origin-left", cls as string)} style={{ width: `${(v as number) * 100}%` }} />
                </div>
                <span className="w-16 shrink-0 text-right text-sm font-semibold">
                  <span className="sr-only">{name as string}: </span>
                  {fmt(r, v as number)}
                </span>
              </div>
            ))}
          </li>
        ))}
      </ul>
      {note && <div className="font-serif text-base text-muted">{note}</div>}
      <TableView
        head={["", a, b]}
        rows={rows.map((r) => [r.label, fmt(r, r.a), fmt(r, r.b)])}
      />
    </figure>
  );
}

/* ------------------------------------------------------------------ details */

function More({ title, children, id }: { title: string; children: ReactNode; id?: string }) {
  return (
    <details id={id} className="group scroll-mt-24 border-t-2 border-rule">
      <summary className="flex cursor-pointer items-center justify-between gap-4 py-4 text-xl font-bold tracking-tight hover:text-muted">
        {title}
        <Plus className="size-5 shrink-0 transition-transform group-open:rotate-45" aria-hidden="true" />
      </summary>
      <div className="max-w-[72ch] space-y-3 pb-8 font-serif text-lg leading-relaxed">{children}</div>
    </details>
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
  const c = MENDELEY_CITATION;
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
        Nga të dhënat te rezultati, në katër hapa. Rezultati tregon sinjale rreziku, jo provë korrupsioni.
      </PageHeader>

      <Pipeline />

      <section id="te-dhenat" className="scroll-mt-24">
        <SectionHead title="Të dhënat janë sintetike" />
        <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <p className="max-w-[62ch] font-serif text-lg leading-relaxed">
            Të gjitha të dhënat në Hëna janë sintetike: spitalet, kompanitë, NIPT-et dhe tenderët janë të krijuar dhe
            nuk përkojnë me asnjë subjekt real. I modeluam vetëm me statistika përmbledhëse të prokurimeve të
            shëndetësisë 2013–2025, jo me regjistra realë.
          </p>
          <p className="max-w-[62ch] font-serif text-lg leading-relaxed text-muted">
            Për të testuar modelet, futëm anomali të fshehura (p.sh. fitues i përsëritur, rotacion, konkurrencë e
            rreme). Çelësi i tyre ruhet veçmas: as aplikacioni as modeli nuk e lexojnë.
          </p>
        </div>
      </section>

      <section id="shembulli" className="scroll-mt-24">
        <SectionHead
          title="Si ndërtohet një rezultat"
          description="Një tender i vërtetë nga baza, hap pas hapi. Ndizni ose fikni treguesit te hapi 2."
        />
        <Example meta={meta.data} />
      </section>

      <section id="nivelet" className="scroll-mt-24">
        <SectionHead
          title="Tre nivele"
          description="Faqet tregojnë së pari nivelin, pastaj numrin. Niveli thotë «më i rrezikshëm se të ngjashmit», jo «i korruptuar»."
        />
        <div className="max-w-4xl">
          <ScaleBands />
        </div>
      </section>

      <section id="matjet" className="scroll-mt-24">
        <SectionHead
          title="Sa mirë funksionon"
          description="Modelet u ngrinë para testit. Testi: 4 388 tenderë të rinj, 214 me anomali të fshehura. Çelësi u lexua një herë, në fund."
        />
        <div className="grid gap-12 lg:grid-cols-3">
          <PairChart
            title="Modeli i rrezikut"
            a="v1"
            b="v2 (në përdorim)"
            rows={[
              { label: "Saktësia në 50 të parët", a: 0.68, b: 0.58 },
              { label: "Saktësia në 214 të parët", a: 0.35, b: 0.4 },
              { label: "Anomali të gjetura në 10% e parë", a: 0.44, b: 0.53 },
              { label: <><Term t="AUC" /> (0–1)</>, a: 0.82, b: 0.89, auc: true },
            ]}
            note="v2 është më i mirë në tërësi, por më i dobët te 50 të parët. Rotacioni i fshehur nuk u gjet (AUC 0,60): e raportojmë si dobësi."
          />
          <PairChart
            title="Nënsektori i tenderit"
            a="Rregullat"
            b="Klasifikuesi"
            rows={[
              { label: "Shabllone të paparë (1 160 tituj)", a: 0.67, b: 0.508 },
              { label: "Shabllone të njohur", a: 0.594, b: 0.999 },
            ]}
            note={
              <>
                Klasifikuesi (<Term t="TF-IDF" />) mëson shabllonet, jo nënsektorin. Prandaj modeli përdor rregullat.
              </>
            }
          />
          <PairChart
            title="Leximi i 300 dokumenteve"
            a="Rregullat"
            b="Gemini"
            rows={[
              { label: "Sasia dhe çmimi për njësi", a: 0.827, b: 0.993 },
              { label: "… me formulime të reja", a: 0.662, b: 0.987 },
              { label: <>Kërkesa për një markë: <Term t="saktësia" /></>, a: 0.635, b: 1 },
              { label: <>Kërkesa për një markë: <Term t="recall" /></>, a: 0.581, b: 0.989 },
            ]}
            note="Gemini lexon shumë më mirë; kur nuk ka çelës ose thirrja dështon, përdoren rregullat."
          />
        </div>
      </section>

      <section id="detajet" className="scroll-mt-24">
        <SectionHead title="Detajet teknike" description="Për ata që duan formulat, pragjet dhe versionet." />
        <div>
          <More title="Modeli i rrezikut v2: formula dhe peshat" id="modeli">
            <p>
              Modeli është i ngrirë
              {meta.data?.model_version && (
                <>
                  {" "}
                  (versioni <code className="font-mono text-base">{meta.data.model_version}</code>)
                </>
              )}
              : kodi dhe pragjet nuk ndryshojnë pas vlerësimit.
            </p>
            <ul className="list-disc space-y-1 pl-6">
              <li>
                Treguesit bashkohen me <Term t="noisy-OR" />: treguesit = 1 − Π(1 − peshë × forcë).
              </li>
              <li>
                <Term t="Isolation Forest" /> merr 10% të peshës dhe shpjegohet me <Term t="SHAP" />. Nuk mund ta
                kalojë një tender pa tregues mbi një me tregues.
              </li>
              <li>Rezultati = përqindëshi i 0,9 × treguesit + 0,1 × anomalia brenda nënsektorit.</li>
            </ul>
            {meta.data && (
              <Table
                head={["Treguesi", "Grupi", "Pesha"]}
                rows={meta.data.flags.map((f) => [
                  f.label,
                  FLAG_GROUP_LABELS[f.group],
                  w ? formatNumber(w[f.code], 2) : "—",
                ])}
              />
            )}
            <p className="text-base text-muted">
              Pragjet vijnë nga statistikat reale të kalibrimit (p.sh. fitues i përsëritur nga 21%, mediana reale,
              deri në 64%), nga standarde të botuara (<Term t="HHI" /> &gt; 0,25 «shumë i përqendruar», udhëzimet e
              OECD) ose nga arsyetimi i shkruar në kod. Asnjë prag nuk u zgjodh duke parë rezultatet e matjeve.
            </p>
          </More>
          <More title="Rrjeti i kompanive">
            <p>
              Institucionet dhe kompanitë janë nyje; një vijë lidh një institucion me një kompani që ka fituar te ai.
              Grupet gjenden me metodën <Term t="Louvain" />. Prej rrjetit vijnë tre tregues:
            </p>
            <ul className="list-disc space-y-1 pl-6">
              <li>
                <strong>Rotacioni</strong>: dy kompani fitojnë me radhë te i njëjti institucion dhe atje nuk
                konkurrojnë vërtet. Gjasat që të jetë rastësi duhet të jenë ≤ 0,25.
              </li>
              <li>
                <strong>Pronari i përbashkët</strong>: dy ofertues të të njëjtit tender kanë një pronar të
                përbashkët. Kodet e pronarëve nuk shfaqen kurrë.
              </li>
              <li>
                <strong>Përqendrimi</strong>: <Term t="HHI" /> i shpenzimeve të institucionit, për institucione me ≥ 10
                tenderë.
              </li>
            </ul>
            {meta.data?.graph_version && (
              <p className="text-base text-muted">
                Versioni i grafit: <code className="font-mono">{meta.data.graph_version}</code>
              </p>
            )}
          </More>
          <More title="Dokumentet, modeli gjuhësor dhe «Ma shpjego»">
            <p>
              Për 300 tenderë furnizimi ka dokumente sintetike. Prej tyre nxirret sasia (dhe çmimi për njësi) dhe
              kërkesat që duken të shkruara për një markë.
            </p>
            <ul className="list-disc space-y-1 pl-6">
              <li>
                <strong>Gemini</strong> (<Term t="LLM" />) përgjigjet në JSON dhe kopjon provën nga dokumenti. Kodi
                mban vetëm atë që gjendet fjalë për fjalë në tekst.
              </li>
              <li>
                <strong>Rezerva</strong>: pa çelës API, ose kur thirrja dështon, përdoren rregullat dhe arsyeja
                shfaqet.
              </li>
              <li>
                <strong>«Ma shpjego»</strong> shkruhet vetëm nga faktet e tenderit. Përgjigja refuzohet nëse ka një
                numër ose një emër të përveçëm që nuk është te faktet; fjalët e zakonshme (p.sh. «Spitali») dhe
                trajtat e emrave («Spitalin») lejohen. Shënimi «jo provë korrupsioni» shtohet nga kodi.
              </li>
            </ul>
            {llm.data && (
              <p className="bg-surface-2 px-4 py-3 font-sans text-base">
                Tani:{" "}
                {llm.data.mode === "llm"
                  ? `modeli gjuhësor është aktiv (${llm.data.provider}, ${llm.data.model}).`
                  : `përdoren rregullat dhe shabllonet${llm.data.reason ? ` (${llm.data.reason})` : ""}.`}{" "}
                Vetëm dokumente sintetike i dërgohen ofruesit.
              </p>
            )}
          </More>
        </div>
      </section>

      <section id="burimet" className="scroll-mt-24">
        <SectionHead title="Burimet dhe licenca" as="h3" thin />
        <div className="max-w-[80ch] space-y-2 text-base text-muted">
          <p>
            {c.authors} ({c.year}). <em>{c.title}</em>. {c.publisher}, {c.version}.{" "}
            <a className="link text-text" href={`https://doi.org/${c.doi}`} target="_blank" rel="noreferrer">
              doi:{c.doi}
            </a>
            . Licenca{" "}
            <a className="link text-text" href={c.licenseUrl} target="_blank" rel="noreferrer">
              {c.license}
            </a>
            . Të dhënat për Shqipërinë burojnë nga Agjencia e Prokurimit Publik (app.gov.al). Hëna përdor vetëm
            statistika të agreguara prej tyre; të dhënat sintetike dhe eksportet CSV shpërndahen me të njëjtën
            licencë.
          </p>
          <p>
            Komisioni i Prokurimit Publik: ankesat në formatin OCDS, Open Contracting Data Registry,{" "}
            <a
              className="link text-text"
              href="https://data.open-contracting.org/en/publication/134"
              target="_blank"
              rel="noreferrer"
            >
              publikimi 134
            </a>
            , licenca CC BY 4.0 (vetëm statistika të agreguara).
          </p>
        </div>
      </section>
    </div>
  );
}
