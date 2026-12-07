import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Search } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { BarList, LevelBar } from "../components/charts";
import { CountUp } from "../components/CountUp";
import { YearChart } from "../components/Profile";
import { FlagChips, LevelMeter } from "../components/RiskLevel";
import { Alert } from "../components/ui/Alert";
import { SectionHead } from "../components/ui/Card";
import { cx } from "../components/ui/cx";
import { Skeleton } from "../components/ui/Spinner";
import { api } from "../lib/api";
import { useMe } from "../lib/auth";
import { formatLek, formatNumber, formatPercent } from "../lib/format";
import { FLAG_SHORT, LEVEL_BY_CODE, searchLink, type Dashboard, type TenderItem } from "../lib/platform";

/** The one quiet moon on the page: a waxing crescent above the standfirst. */
function Crescent() {
  return (
    <svg viewBox="0 0 48 48" className="size-11 text-muted" aria-hidden="true">
      <circle cx="24" cy="24" r="21" fill="none" stroke="currentColor" strokeWidth="1.2" strokeOpacity="0.5" />
      <path d="M24 3a21 21 0 0 1 0 42a12 21 0 0 0 0-42z" fill="currentColor" fillOpacity="0.85" />
    </svg>
  );
}

function SearchEntry() {
  const navigate = useNavigate();
  const [q, setQ] = useState("");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    navigate(q.trim() ? searchLink({ q: q.trim() }) : "/tenderet");
  };
  return (
    <form onSubmit={submit} role="search" className="mt-4 flex border-2 border-rule bg-surface">
      <label htmlFor="home-q" className="sr-only">
        Kërko tenderë
      </label>
      <input
        id="home-q"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder="p.sh. barna anestezike, SIN-T-000123"
        className="min-w-0 flex-1 bg-transparent px-4 py-3 text-base outline-none placeholder:text-muted"
      />
      <button type="submit" className="flex items-center gap-2 bg-primary px-5 font-semibold text-primary-fg hover:bg-primary-hover">
        <Search className="size-4" aria-hidden="true" />
        Kërko
      </button>
    </form>
  );
}

function Entry({
  n,
  title,
  body,
  to,
  cta,
  children,
  tour,
}: {
  n: number;
  title: string;
  body: string;
  to: string;
  cta?: string;
  children?: ReactNode;
  tour: string;
}) {
  return (
    <div className="flex min-w-0 flex-col border-rule py-6 md:border-r md:pr-8 md:last:border-r-0" data-tour={tour}>
      <span className="text-sm font-bold text-muted">{n}</span>
      <Link to={to} className="group mt-1 inline-flex items-center gap-2 text-2xl font-extrabold tracking-tight sm:text-3xl">
        {title}
        <ArrowRight className="size-6 transition-transform group-hover:translate-x-1" aria-hidden="true" />
      </Link>
      <p className="mt-2 font-serif text-lg text-muted">{body}</p>
      {children}
      {cta && (
        <Link to={to} className="link mt-auto pt-4 text-base font-semibold">
          {cta}
        </Link>
      )}
    </div>
  );
}

/** One of the five riskiest tenders, as a readable card. */
function TenderCard({ t, rank }: { t: TenderItem; rank: number }) {
  const level = t.level ? LEVEL_BY_CODE[t.level] : null;
  return (
    <article className="lift flex w-full flex-col gap-3 border border-border border-t-4 border-t-risk bg-surface p-5">
      <div className="flex items-start justify-between gap-3">
        <span className="text-4xl leading-none font-extrabold tracking-tight text-muted" aria-label={`Vendi ${rank}`}>
          {rank}
        </span>
        {level && t.level && (
          <span className={cx("inline-flex items-center gap-1.5 text-sm font-bold", level.text)}>
            <LevelMeter level={t.level} /> Rrezik {level.label}
          </span>
        )}
      </div>
      <h3 className="text-xl leading-tight font-bold tracking-tight">
        <Link to={`/tenderet/${t.id}`} className="link-slide">
          {t.title ?? t.key}
        </Link>
      </h3>
      <p className="font-serif text-base text-muted">
        {t.institution?.name} → {t.winner?.name}
      </p>
      <div className="border-t border-border pt-3">
        <FlagChips codes={t.flags} max={3} />
      </div>
      <p className="mt-auto pt-1 text-lg font-bold">{formatLek(t.value)}</p>
    </article>
  );
}

function Stats({ d }: { d: Dashboard }) {
  const high = d.levels.larte ?? 0;
  return (
    <div className="grid gap-12 lg:grid-cols-[1fr_1.5fr_1.2fr] lg:gap-0 lg:divide-x lg:divide-border">
      <figure className="lg:pr-10">
        <figcaption className="text-xl font-bold tracking-tight">Niveli i rrezikut</figcaption>
        <p className="mt-1 font-serif text-base text-muted">
          Çdo tender krahasohet me të ngjashmit e vet, ndaj 1 në 10 është «i lartë».
        </p>
        <p className="mt-5 text-6xl leading-none font-extrabold tracking-tight text-risk">
          <CountUp value={high} />
        </p>
        <p className="mt-1 mb-5 font-semibold">tenderë me rrezik të lartë</p>
        <LevelBar levels={d.levels} />
        <Link to="/tenderet?level=larte" className="link mt-4 inline-block font-semibold">
          Shiko tenderët me rrezik të lartë
        </Link>
      </figure>
      <figure className="lg:px-10">
        <figcaption className="text-xl font-bold tracking-tight">Tenderë çdo vit</figcaption>
        <p className="mt-1 mb-4 font-serif text-base text-muted">Në të kuqe: ata me rrezik të lartë.</p>
        <YearChart rows={d.by_year} noun="Tenderë" />
      </figure>
      <figure className="lg:pl-10">
        <figcaption className="text-xl font-bold tracking-tight">Sinjalet më të shpeshta</figcaption>
        <p className="mt-1 mb-4 font-serif text-base text-muted">
          Pjesa e tenderëve ku ndizet secili. {formatPercent(d.with_flag / d.scored)} kanë të paktën një.
        </p>
        <BarList
          max={0.35}
          items={d.flags.slice(0, 6).map((f) => ({
            key: f.code,
            label: FLAG_SHORT[f.code] ?? f.label,
            title: f.label,
            value: f.share ?? 0,
            display: formatPercent(f.share),
            to: searchLink({ flag: f.code }),
          }))}
        />
      </figure>
    </div>
  );
}

export function HomePage() {
  const me = useMe();
  const q = useQuery({
    queryKey: ["stats", "dashboard"],
    queryFn: () => api<Dashboard>("/api/stats/dashboard"),
  });
  const d = q.data;
  const name = me.data?.display_name;

  return (
    <div className="space-y-16 lg:space-y-20">
      <section className="grid gap-8 pt-2 lg:grid-cols-[1.3fr_1fr] lg:items-end lg:gap-20" data-tour="hero">
        <div>
          <p className="text-sm font-bold tracking-[0.08em] text-muted uppercase">
            {name ? `Mirë se vini, ${name}` : "Mirë se vini"} · Prokurimet e shëndetësisë 2013–2025
          </p>
          <h1 className="mt-4 text-4xl font-extrabold tracking-[-0.04em] sm:text-5xl lg:text-[4.75rem] lg:leading-[0.98]">
            Cilët tenderë duhen parë më nga afër?
          </h1>
        </div>
        <div className="max-w-measure">
          <Crescent />
          <p className="mt-4 font-serif text-xl leading-relaxed sm:text-[1.375rem]">
            Hëna lexon {d ? formatNumber(d.scored) : "mijëra"} tenderë të shëndetësisë dhe nxjerr në pah ata me
            më shumë sinjale rreziku, që t’i kontrolloni ju.
          </p>
          <p className="mt-4 border-t border-border pt-3 text-base text-muted">
            Sinjale rreziku, jo provë korrupsioni. Të dhënat janë sintetike.
          </p>
        </div>
      </section>

      <nav aria-label="Ku të filloni" className="grid grid-cols-[minmax(0,1fr)] border-t-[3px] border-rule md:grid-cols-[1.4fr_1fr_1fr] md:gap-8">
        <Entry n={1} title="Kërko tenderë" body="Sipas blerësit, fituesit, vitit ose sinjalit." to="/tenderet" tour="search">
          <SearchEntry />
        </Entry>
        <Entry
          n={2}
          title="Institucionet"
          body="Blerësit, të renditur sipas rrezikut të tenderëve të tyre."
          to="/institucionet"
          cta="Shiko renditjen"
          tour="institutions"
        />
        <Entry
          n={3}
          title="Rrjeti"
          body="Kush fiton te kush, dhe kush fiton me radhë."
          to="/rrjeti"
          cta="Hap rrjetin"
          tour="network"
        />
      </nav>

      {q.isError && (
        <Alert tone="danger" title="Përmbledhja nuk u ngarkua">
          {q.error.message}
        </Alert>
      )}
      {q.isPending && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5" role="status">
          <span className="sr-only">Duke u ngarkuar…</span>
          {[0, 1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-56" />
          ))}
        </div>
      )}
      {d && !d.model_version && (
        <Alert tone="info" title="Modeli i rrezikut nuk është llogaritur ende">
          Ekzekutoni <code>python -m app.risk.run</code> në backend.
        </Alert>
      )}

      {d?.model_version && (
        <>
          <section data-tour="top">
            <SectionHead
              title="Pesë tenderët për t’u parë së pari"
              description="Secili krahasuar me tenderët e ngjashëm."
              action={
                <Link to="/tenderet" className="link text-base font-semibold">
                  Të gjithë tenderët
                </Link>
              }
            />
            <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5" data-stagger>
              {d.top_tenders.slice(0, 5).map((t, i) => (
                <li key={t.id} className="flex">
                  <TenderCard t={t} rank={i + 1} />
                </li>
              ))}
            </ol>
          </section>

          <section data-tour="stats">
            <SectionHead title="Në shifra" />
            <Stats d={d} />
          </section>
        </>
      )}
    </div>
  );
}
