import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Network } from "lucide-react";
import { Link, useParams } from "react-router";
import { EntityLink } from "../components/Bits";
import { BarList, StatTile } from "../components/charts";
import { RiskOverviewCard, RotationList, SectionCard, YearChart } from "../components/Profile";
import { TenderTable } from "../components/TenderTable";
import { Alert } from "../components/ui/Alert";
import { PageLoader } from "../components/ui/Spinner";
import { api } from "../lib/api";
import { formatLek, formatNumber, formatPercent } from "../lib/format";
import { NETWORK_LINK, searchLink, type CompanyProfile, type SearchResult } from "../lib/platform";

export function CompanyPage() {
  const { id } = useParams();
  const q = useQuery({
    queryKey: ["company", id],
    queryFn: () => api<CompanyProfile>(`/api/companies/${id}`),
  });
  const wins = useQuery({
    queryKey: ["tenders", "company", id],
    queryFn: () => api<SearchResult>(`/api/tenders?company=${id}&page_size=10`),
  });
  if (q.isPending) return <PageLoader />;
  if (q.isError)
    return (
      <Alert tone="danger" title="Kompania nuk u ngarkua">
        {q.error.message}
      </Alert>
    );
  const c = q.data;
  const s = c.stats;
  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <Link to="/tenderet" className="inline-flex items-center gap-1 text-sm text-muted hover:text-text">
          <ArrowLeft className="size-4" aria-hidden="true" />
          Tenderët
        </Link>
        <p className="text-sm text-muted">Kompani · NIPT {c.nipt}</p>
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h1 className="text-2xl font-semibold tracking-tight">{c.name}</h1>
          <Link
            to={NETWORK_LINK.company(c.id)}
            className="inline-flex items-center gap-1.5 text-sm text-primary underline-offset-2 hover:underline"
          >
            <Network className="size-4" aria-hidden="true" />
            Shiko në rrjet
          </Link>
        </div>
      </header>

      <section aria-label="Përmbledhje" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile label="Tenderë të fituar" value={formatNumber(s.wins)} hint={`nga ${formatNumber(s.bids)} oferta`} />
        <StatTile label="Shkalla e fitimit" value={formatPercent(s.win_rate)} />
        <StatTile label="Vlera e fituar" value={formatLek(s.total_value)} />
        <StatTile label="Institucione blerëse" value={formatNumber(s.n_buyers)} />
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <RiskOverviewCard
          risk={c.risk}
          title="Rreziku i tenderëve të fituar"
          description="Nivelet dhe treguesit e modelit v2 për tenderët që fitoi kjo kompani."
          filter={{ company: c.id }}
        />
        <SectionCard title="Fitoret sipas vitit" description="Numri i tenderëve të fituar çdo vit.">
          <YearChart rows={c.by_year} noun="Fitore" />
        </SectionCard>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <SectionCard
          title="Institucionet"
          description="Ku fiton: vlera e fituar dhe pjesa e saj në shpenzimet e institucionit."
        >
          <BarList
            items={c.institutions.map((i) => ({
              key: i.id,
              label: i.name,
              value: i.value,
              display: formatLek(i.value),
              sub: `${formatNumber(i.wins)} fitore · ${formatPercent(i.share, 1)} e shpenzimeve të institucionit`,
              to: `/institucionet/${i.id}`,
            }))}
          />
        </SectionCard>
        <div className="space-y-6">
          <SectionCard
            title="Kompani motra"
            description="Kompani me të paktën një pronar të përbashkët (kodet e pronarëve nuk shfaqen)."
          >
            {c.sisters.length === 0 ? (
              <p className="text-sm text-muted">Asnjë kompani me pronar të përbashkët.</p>
            ) : (
              <ul className="space-y-1.5 text-sm">
                {c.sisters.map((x) => (
                  <li key={x.id} className="flex justify-between gap-3">
                    <EntityLink to={`/kompanite/${x.id}`}>{x.name}</EntityLink>
                    <span className="text-xs text-muted">
                      {x.cobids > 0 ? `ofertuan bashkë në ${x.cobids} tenderë` : "nuk ofertuan bashkë"}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </SectionCard>
          <SectionCard
            title="Rotacion i mundshëm"
            description="Çifte kompanish që fitojnë me radhë te i njëjti institucion."
          >
            <RotationList pairs={c.rotation} self={c.id} />
          </SectionCard>
        </div>
      </div>

      <SectionCard
        title="Tenderët e fituar me rrezikun më të lartë"
        action={
          <Link
            to={searchLink({ company: c.id })}
            className="text-sm text-primary underline-offset-2 hover:underline"
          >
            Të gjithë ({formatNumber(s.wins)}) →
          </Link>
        }
      >
        {wins.data ? (
          <div className="-mx-5 -my-4">
            <TenderTable items={wins.data.items} hideWinner />
          </div>
        ) : (
          <p className="text-sm text-muted">Duke u ngarkuar…</p>
        )}
      </SectionCard>
    </div>
  );
}
