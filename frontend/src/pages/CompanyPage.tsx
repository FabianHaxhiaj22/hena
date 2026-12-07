import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Network } from "lucide-react";
import { Link, useParams } from "react-router";
import { EntityLink } from "../components/Bits";
import { BarList, StatTile } from "../components/charts";
import { RiskOverviewCard, RotationGroupList, RotationList, SectionCard, YearChart } from "../components/Profile";
import { TenderTable } from "../components/TenderTable";
import { Term } from "../components/Term";
import { Alert } from "../components/ui/Alert";
import { PageHeader } from "../components/ui/Card";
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
    <div className="space-y-14">
      <PageHeader
        kicker={
          <span className="flex flex-wrap items-center gap-x-2">
            <Link to="/tenderet" className="inline-flex items-center gap-1 hover:text-text">
              <ArrowLeft className="size-4" aria-hidden="true" /> Tenderët
            </Link>
            <span aria-hidden="true">·</span> Kompani · <Term t="NIPT" /> {c.nipt}
          </span>
        }
        title={c.name}
        action={
          <Link to={NETWORK_LINK.company(c.id)} className="link inline-flex items-center gap-1.5 font-semibold">
            <Network className="size-4" aria-hidden="true" /> Shiko në rrjet
          </Link>
        }
      />

      <section aria-label="Përmbledhje" className="grid grid-cols-2 gap-6 lg:grid-cols-4">
        <StatTile label="Tenderë të fituar" value={s.wins} hint={`nga ${formatNumber(s.bids)} oferta`} />
        <StatTile label="Shkalla e fitimit" value={formatPercent(s.win_rate)} />
        <StatTile label="Vlera e fituar" value={formatLek(s.total_value)} />
        <StatTile label="Institucione blerëse" value={s.n_buyers} />
      </section>

      <div className="grid gap-12 lg:grid-cols-2">
        <RiskOverviewCard
          risk={c.risk}
          title="Rreziku i tenderëve të fituar"
          description="Nivelet dhe sinjalet e tenderëve që fitoi kjo kompani."
          filter={{ company: c.id }}
        />
        <SectionCard title="Fitoret sipas vitit" description="Sa tenderë fitoi çdo vit.">
          <YearChart rows={c.by_year} noun="Fitore" />
        </SectionCard>
      </div>

      <div className="grid gap-12 lg:grid-cols-2">
        <SectionCard title="Ku fiton" description="Vlera e fituar dhe pjesa e saj në shpenzimet e secilit blerës.">
          <BarList
            items={c.institutions.map((i) => ({
              key: i.id,
              label: i.name,
              value: i.value,
              display: formatLek(i.value),
              sub: `${formatNumber(i.wins)} fitore · ${formatPercent(i.share, 1)} e shpenzimeve të blerësit`,
              to: `/institucionet/${i.id}`,
            }))}
          />
        </SectionCard>
        <div className="space-y-12">
          <SectionCard
            title="Kompani motra"
            description="Me të paktën një pronar të përbashkët. Kodet e pronarëve nuk shfaqen."
          >
            {c.sisters.length === 0 ? (
              <p className="text-base text-muted">Asnjë kompani me pronar të përbashkët.</p>
            ) : (
              <ul className="divide-y divide-border border-y border-border text-base">
                {c.sisters.map((x) => (
                  <li key={x.id} className="flex flex-wrap justify-between gap-x-3 py-2.5">
                    <EntityLink to={`/kompanite/${x.id}`}>{x.name}</EntityLink>
                    <span className={x.cobids > 0 ? "text-sm font-semibold text-risk" : "text-sm text-muted"}>
                      {x.cobids > 0 ? `ofertuan bashkë në ${x.cobids} tenderë` : "nuk ofertuan bashkë"}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </SectionCard>
          <SectionCard
            title="Rotacion i mundshëm"
            description="Kompani që fitojnë me radhë te i njëjti institucion."
          >
            {c.rotation_groups ? (
              <RotationGroupList groups={c.rotation_groups} self={c.id} />
            ) : (
              <RotationList pairs={c.rotation} self={c.id} />
            )}
          </SectionCard>
        </div>
      </div>

      <SectionCard
        title="Tenderët e fituar me rrezikun më të lartë"
        action={
          <Link to={searchLink({ company: c.id })} className="link text-base font-semibold">
            Të gjithë ({formatNumber(s.wins)})
          </Link>
        }
      >
        {wins.data ? (
          <TenderTable items={wins.data.items} hideWinner />
        ) : (
          <p className="text-base text-muted">Duke u ngarkuar…</p>
        )}
      </SectionCard>
    </div>
  );
}
