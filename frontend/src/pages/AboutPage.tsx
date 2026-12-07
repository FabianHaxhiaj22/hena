import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  Database,
  Flag,
  Gauge,
  Layers,
  MessageSquareText,
  Share2,
  type LucideIcon,
} from "lucide-react";
import { Link } from "react-router";
import { DISCLAIMER } from "../components/Brand";
import { CountUp } from "../components/CountUp";
import { SectionHead } from "../components/ui/Card";
import { api } from "../lib/api";
import type { Dashboard, RiskMeta } from "../lib/platform";
import { useMediaQuery } from "../lib/useMediaQuery";

/* ------------------------------------------------------------------ hero */

/** The lit part of a moon of radius 70 centred at (100, 100); a smaller rx lights more. */
const LIT = (rx: number) => `M100 30a70 70 0 0 1 0 140a${rx} 70 0 0 0 0-140z`;

/**
 * The moon of the mark, large. Its phase moves very slowly between a thin crescent and
 * the mark's half moon and back (24 s); with reduced motion it stands still.
 */
function Moon() {
  const reduce = useMediaQuery("(prefers-reduced-motion: reduce)", true);
  return (
    <svg viewBox="0 0 200 200" className="size-28 sm:size-40 lg:size-64 2xl:size-72" aria-hidden="true">
      <circle cx="100" cy="100" r="94" fill="none" className="stroke-border" strokeWidth="1" strokeDasharray="1 6" />
      <circle cx="100" cy="100" r="70" className="fill-surface stroke-rule" strokeWidth="2" />
      <path d={LIT(34)} className="fill-text">
        {!reduce && (
          <animate
            attributeName="d"
            values={`${LIT(34)};${LIT(58)};${LIT(34)}`}
            keyTimes="0;0.5;1"
            dur="24s"
            repeatCount="indefinite"
            calcMode="spline"
            keySplines="0.45 0 0.55 1;0.45 0 0.55 1"
          />
        )}
      </path>
      <circle cx="31" cy="46" r="2" className="fill-muted" />
      <circle cx="176" cy="150" r="1.5" className="fill-muted" />
    </svg>
  );
}

/* --------------------------------------------------------------- numbers */

/**
 * Facts from the repository, not the database (update them with the repo):
 * - 3 risk models: v1, v2, v3, each frozen before its test (benchmark/freeze.json,
 *   freeze_v2.json, freeze_v3.json);
 * - 4 blind test sets, each generated with a new secret seed and read once after the freeze
 *   (the four risk-model reports in the docs: risk-model-benchmark.md,
 *   risk-model-v1-replication-v2.md, risk-model-v2-evaluation-v3.md,
 *   risk-model-v3-evaluation-v4.md);
 *
 * The fifth figure, the years the data covers, comes from the database like the first two. It
 * replaced a count of reviewed pull requests, which went stale with every merge and can't be
 * read from git either (pull requests are merged by fast-forward, so they leave no merge commit).
 */
const REPO_FACTS = { models: 3, blindTests: 4 };

/** The span of years with tenders in the database, first to last (both counted). */
function yearsCovered(rows: { year: number; tenders: number }[] | undefined) {
  const years = (rows ?? []).filter((r) => r.tenders > 0).map((r) => r.year);
  if (years.length === 0) return undefined;
  const first = Math.min(...years);
  const last = Math.max(...years);
  return { count: last - first + 1, first, last };
}

interface Figure {
  value: number | undefined;
  label: string;
  note: string;
}

function Figures({ figures }: { figures: Figure[] }) {
  return (
    <dl className="grid grid-cols-2 gap-x-6 gap-y-10 sm:grid-cols-3 lg:grid-cols-5" data-stagger>
      {figures.map((f) => (
        <div key={f.label} className="border-t-2 border-rule pt-4">
          <dt className="sr-only">{f.label}</dt>
          <dd className="text-5xl leading-none font-extrabold tracking-[-0.04em] tabular-nums sm:text-6xl">
            {f.value === undefined ? <span className="text-muted">–</span> : <CountUp value={f.value} />}
          </dd>
          <dd className="mt-3 text-base font-bold" aria-hidden="true">
            {f.label}
          </dd>
          <dd className="mt-1 text-sm text-muted">{f.note}</dd>
        </div>
      ))}
    </dl>
  );
}

/* -------------------------------------------------------------- pipeline */

const STEPS: { icon: LucideIcon; title: string; text: string }[] = [
  { icon: Database, title: "Të dhënat", text: "Tenderë, oferta, ankesa, pronarë" },
  { icon: Flag, title: "Treguesit", text: "Sinjale rreziku për çdo tender" },
  { icon: Share2, title: "Rrjeti", text: "Kush fiton me kë dhe me radhë" },
  { icon: Layers, title: "Modeli", text: "Familjet e provave dhe Isolation Forest" },
  { icon: Gauge, title: "Pikët", text: "0–100: sa lart në listë" },
  { icon: MessageSquareText, title: "Shpjegimi", text: "Arsyet, provat, «Ma shpjego»" },
];

function Pipeline() {
  return (
    <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6 lg:gap-0" data-stagger>
      {STEPS.map(({ icon: Icon, title, text }, i) => (
        <li key={title} className="relative flex gap-4 lg:flex-col lg:gap-3 lg:pr-6">
          <div className="relative flex items-center lg:w-full">
            <span className="grid size-12 shrink-0 place-items-center rounded-full border-2 border-rule bg-surface">
              <Icon className="size-5" aria-hidden="true" />
            </span>
            {i < STEPS.length - 1 && (
              <span className="mx-2 hidden h-0.5 flex-1 bg-rule lg:block" aria-hidden="true">
                <ArrowRight className="relative -top-[7px] ml-auto -mr-1.5 size-4" />
              </span>
            )}
          </div>
          <div>
            <p className="text-sm font-semibold text-muted tabular-nums">{String(i + 1).padStart(2, "0")}</p>
            <h3 className="text-lg font-bold tracking-tight">{title}</h3>
            <p className="text-base text-muted">{text}</p>
          </div>
        </li>
      ))}
    </ol>
  );
}

/* -------------------------------------------------------------- timeline */

/** From the git history and the pull requests on GitHub (merge dates). */
const JOURNEY: { when: string; title: string; text: string; prs?: string }[] = [
  { when: "Tetor 2026", title: "Ideja", text: "Të dish cilët tenderë të shëndetësisë t’i lexosh së pari." },
  {
    when: "24 nëntor",
    title: "Themelet",
    text: "Llogaritë, baza e të dhënave dhe gjeneruesi i të dhënave sintetike.",
    prs: "#1–#3",
  },
  {
    when: "25 nëntor",
    title: "Modeli v1",
    text: "Shtatë sinjale, Isolation Forest dhe testi i parë i verbër.",
    prs: "#4",
  },
  {
    when: "29 nëntor",
    title: "Rrjeti dhe modeli v2",
    text: "Grafi i kompanive, pronarët e përbashkët, njëmbëdhjetë tregues.",
    prs: "#5–#7",
  },
  {
    when: "1 dhjetor",
    title: "Platforma",
    text: "Faqet, dizajni «Letër», Gemini, monitorimi, vlerësimet, dosja PDF.",
    prs: "#8–#14",
  },
  {
    when: "7 dhjetor",
    title: "Modeli v3 dhe ridizajni",
    text: "Familjet e provave, testi i verbër në v4, një pamje më e qetë.",
    prs: "#15–#18",
  },
];

function Journey() {
  return (
    <ol className="grid gap-0 lg:grid-cols-6" data-stagger>
      {JOURNEY.map((j, i) => {
        const last = i === JOURNEY.length - 1;
        return (
          <li key={j.title} className="relative flex gap-5 pb-8 lg:block lg:pr-6 lg:pb-0">
            {/* The line: down the left on phones, across the top from lg. */}
            {!last && (
              <span
                className="absolute top-4 left-[7px] h-full w-0.5 bg-border lg:top-[7px] lg:left-4 lg:h-0.5 lg:w-full"
                aria-hidden="true"
              />
            )}
            <span
              className={
                "relative z-10 mt-1 block size-4 shrink-0 rounded-full border-2 border-rule lg:mt-0 " +
                (last ? "bg-text" : "bg-bg")
              }
              aria-hidden="true"
            />
            <div className="lg:mt-5">
              <p className="text-sm font-semibold text-muted">
                <time>{j.when}</time>
                {j.prs && <span className="font-normal"> · PR {j.prs}</span>}
              </p>
              <h3 className="mt-1 text-lg leading-snug font-bold tracking-tight">{j.title}</h3>
              <p className="mt-1 max-w-measure font-serif text-base">{j.text}</p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

/* ------------------------------------------------------------ principles */

const PRINCIPLES: { title: string; text: string }[] = [
  {
    title: "Sinjale, jo akuza",
    text: "Çdo pikë tregon ku të shikosh, jo kush është fajtor. Arsyet dhe provat qëndrojnë gjithmonë pranë saj.",
  },
  {
    title: "Metodë e hapur",
    text: "Çdo prag dhe peshë ka arsyen e shkruar pranë. Çdo numër gjurmohet te versioni i modelit që e dha.",
  },
  {
    title: "Test i verbër",
    text: "Modeli ngrihet para se të lexohet çelësi i përgjigjeve. Tregojmë edhe ku doli më keq.",
  },
];

/* ------------------------------------------------------------------ team */

/** The team. Names, roles and what each one owns: no emails, phones or other contact details. */
const TEAM: { name: string; initials: string; role: string; owns: string[] }[] = [
  {
    name: "Fabian Haxhiaj",
    initials: "FH",
    role: "Të dhënat, cloud dhe analiza e rrjetit",
    owns: [
      "Gjeneruesi i të dhënave sintetike",
      "Rrjeti i kompanive: grupet, rotacioni, përqendrimi",
      "Infrastruktura dhe monitorimi",
    ],
  },
  {
    name: "Avni Zeneli",
    initials: "AZ",
    role: "Modeli i rrezikut dhe vlerësimi",
    owns: ["Modelet e rrezikut v1, v2 dhe v3", "Testet e verbëra dhe matjet", "Eksploro modelin dhe Vlerësimet"],
  },
  {
    name: "Arbi Varvarica",
    initials: "AV",
    role: "Modeli gjuhësor dhe platforma",
    owns: ["Leximi i dokumenteve me Gemini dhe «Ma shpjego»", "Platforma dhe dizajni «Letër»", "Dosja PDF e tenderit"],
  },
];

/** The stack, each with what it does in Hëna. */
const STACK: { name: string; use: string }[] = [
  { name: "FastAPI", use: "API-ja" },
  { name: "PostgreSQL", use: "Baza e të dhënave" },
  { name: "React", use: "Faqet" },
  { name: "scikit-learn", use: "Anomalitë, klasifikuesi" },
  { name: "NetworkX", use: "Rrjeti i kompanive" },
  { name: "Gemini", use: "Leximi i dokumenteve" },
  { name: "Docker", use: "Shërbimet" },
  { name: "Prometheus", use: "Matjet" },
  { name: "Grafana", use: "Monitorimi" },
];

/* ------------------------------------------------------------------ page */

export function AboutPage() {
  const dash = useQuery({ queryKey: ["stats", "dashboard"], queryFn: () => api<Dashboard>("/api/stats/dashboard") });
  const meta = useQuery({
    queryKey: ["risk-meta"],
    queryFn: () => api<RiskMeta>("/api/risk/meta"),
    staleTime: 5 * 60_000,
  });

  const years = yearsCovered(dash.data?.by_year);
  const figures: Figure[] = [
    { value: dash.data?.scored, label: "tenderë të analizuar", note: "Çdo tender i shëndetësisë në bazë, me pikë dhe arsye" },
    { value: meta.data?.flags.length, label: "tregues rreziku", note: "Secili me pragun dhe arsyen e shkruar" },
    { value: REPO_FACTS.models, label: "modele rreziku", note: "v1, v2 dhe v3, secili i ngrirë para testit" },
    { value: REPO_FACTS.blindTests, label: "teste të verbëra", note: "Secili me të dhëna të reja dhe një farë sekrete" },
    {
      value: years?.count,
      label: "vite prokurimesh",
      note: years ? `Tenderë sintetikë të shëndetësisë, ${years.first}–${years.last}` : "Tenderë sintetikë të shëndetësisë",
    },
  ];

  return (
    <div className="space-y-20 lg:space-y-28">
      <header className="grid items-center gap-8 lg:grid-cols-[minmax(0,1fr)_auto] lg:gap-16">
        <div className="order-2 min-w-0 space-y-5 lg:order-1">
          <p className="text-sm font-semibold text-muted">Rreth nesh</p>
          <h1 className="max-w-[22ch] text-4xl leading-[1.05] font-extrabold tracking-[-0.04em] text-text sm:text-5xl lg:text-6xl 2xl:text-7xl">
            Hëna tregon cilët tenderë të shëndetësisë duhen lexuar së pari.
          </h1>
          <p className="max-w-measure font-serif text-lg sm:text-xl">
            Drita e hënës nuk e ndriçon gjithçka, por mjaftueshëm për të parë ku të shkelësh. Ashtu edhe Hëna: i rendit
            tenderët sipas sinjaleve të rrezikut dhe tregon pse.
          </p>
          <p className="text-sm text-muted">{DISCLAIMER} Të dhënat janë sintetike.</p>
        </div>
        <div className="order-1 lg:order-2">
          <Moon />
        </div>
      </header>

      <section aria-labelledby="shifrat">
        <SectionHead id="shifrat" title="Hëna në shifra" />
        <Figures figures={figures} />
      </section>

      <section aria-labelledby="si-funksionon">
        <SectionHead
          id="si-funksionon"
          title="Si funksionon"
          action={
            <Link to="/metodologjia" className="inline-flex items-center gap-1.5 text-base font-semibold link-slide">
              Si llogaritet çdo hap <ArrowRight className="size-4" aria-hidden="true" />
            </Link>
          }
        />
        <Pipeline />
      </section>

      <section aria-labelledby="rrugetimi">
        <SectionHead id="rrugetimi" title="Rrugëtimi" />
        <Journey />
      </section>

      <section aria-labelledby="parimet">
        <SectionHead id="parimet" title="Parimet" />
        <ul className="grid gap-6 md:grid-cols-3" data-stagger>
          {PRINCIPLES.map((p, i) => (
            <li key={p.title} className="border border-border bg-surface p-6 lg:p-8">
              <p className="text-sm font-semibold text-muted tabular-nums">{String(i + 1).padStart(2, "0")}</p>
              <h3 className="mt-2 text-2xl font-extrabold tracking-[-0.03em]">{p.title}</h3>
              <p className="mt-3 max-w-measure font-serif text-lg leading-relaxed">{p.text}</p>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="ekipi">
        <SectionHead id="ekipi" title="Ekipi" />
        <ul className="grid gap-6 md:grid-cols-3" data-stagger>
          {TEAM.map((m) => (
            <li key={m.name} className="lift border-t-2 border-rule bg-surface p-6 lg:p-8">
              <div className="flex items-center gap-4">
                <span
                  className="grid size-16 shrink-0 place-items-center rounded-full bg-text text-xl font-extrabold tracking-tight text-bg"
                  aria-hidden="true"
                >
                  {m.initials}
                </span>
                <div className="min-w-0">
                  <h3 className="text-xl font-bold tracking-tight">{m.name}</h3>
                  <p className="font-semibold text-muted">{m.role}</p>
                </div>
              </div>
              <ul className="mt-5 space-y-2 border-t border-border pt-4 font-serif text-base">
                {m.owns.map((o) => (
                  <li key={o} className="flex gap-2.5">
                    <span className="mt-[0.6em] size-1.5 shrink-0 rounded-full bg-text" aria-hidden="true" />
                    {o}
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="teknologjite">
        <SectionHead id="teknologjite" title="Teknologjitë" as="h3" thin />
        {/* Spread across the row (one line from about 1500 px), not a cluster on the left. */}
        <ul className="grid grid-cols-[repeat(auto-fit,minmax(9rem,1fr))] gap-2.5" aria-label="Teknologjitë">
          {STACK.map((t) => (
            <li key={t.name} className="border border-rule bg-surface px-3 py-2">
              <span className="block text-sm font-semibold">{t.name}</span>
              <span className="block text-xs text-muted">{t.use}</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="grid gap-10 lg:grid-cols-2 lg:gap-16">
        <div>
          <SectionHead title="Universiteti Polis" as="h3" thin />
          <p className="max-w-measure font-serif text-lg leading-relaxed">
            Hëna është projekti ynë për lëndën e Inteligjencës Artificiale në Universitetin Polis në Tiranë, i ndërtuar
            në faza me një rishikim pas secilës.
          </p>
        </div>
        <div>
          <SectionHead title="Si e ndërtuam" as="h3" thin />
          <p className="max-w-measure font-serif text-lg leading-relaxed">
            Me ndihmën e mjeteve të inteligjencës artificiale për kod, teste dhe tekste. Ne i drejtuam dhe i rishikuam në
            çdo fazë; përgjegjësia për rezultatin, edhe për gabimet, është jona.
          </p>
        </div>
      </section>
    </div>
  );
}
