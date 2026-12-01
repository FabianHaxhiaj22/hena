import { useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowLeft, Network } from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router";
import { BarList, StatTile } from "../components/charts";
import { RiskOverviewCard, RotationList, SectionCard, YearChart } from "../components/Profile";
import { TenderTable } from "../components/TenderTable";
import { Alert } from "../components/ui/Alert";
import { Card } from "../components/ui/Card";
import { cx } from "../components/ui/cx";
import { Select } from "../components/ui/Field";
import { PageLoader } from "../components/ui/Spinner";
import { api } from "../lib/api";
import { formatLek, formatNumber, formatPercent, MISSING } from "../lib/format";
import {
  NETWORK_LINK,
  searchLink,
  type InstitutionDetail,
  type InstitutionRow,
  type SearchResult,
} from "../lib/platform";

const COLUMNS: { key: string; label: string; title: string }[] = [
  { key: "tenders", label: "Tenderë", title: "Numri i tenderëve" },
  { key: "avg_score", label: "Rreziku mesatar", title: "Mesatarja e rezultatit v2 (0–100)" },
  { key: "high_share", label: "Rrezik i lartë", title: "Pjesa e tenderëve me rrezik të lartë" },
  { key: "single_bid_share", label: "Një ofertues", title: "Pjesa e tenderëve me vetëm një ofertues" },
  { key: "hhi", label: "HHI", title: "Përqendrimi i shpenzimeve te furnitorët (0–1)" },
  { key: "top1_share", label: "Furnitori kryesor", title: "Pjesa e vlerës që merr furnitori më i madh" },
];

const MIN_OPTIONS = [1, 10, 30, 100];

export function InstitutionsPage() {
  const [sp, setSp] = useSearchParams();
  const sort = sp.get("rendit") ?? "avg_score";
  const min = Number(sp.get("min") ?? "10") || 10;
  const q = useQuery({
    queryKey: ["institutions", sort, min],
    queryFn: () =>
      api<{ items: InstitutionRow[]; model_version: string | null }>(
        `/api/institutions?sort=${sort}&min_tenders=${min}`,
      ),
  });
  const set = (k: string, v: string, dflt: string) => {
    const next = new URLSearchParams(sp);
    if (v === dflt) next.delete(k);
    else next.set(k, v);
    setSp(next);
  };

  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">Institucionet</h1>
        <p className="max-w-3xl text-sm text-muted">
          Renditja e institucioneve blerëse sipas rrezikut mesatar të tenderëve të tyre, pjesës së
          tenderëve me një ofertues dhe përqendrimit të shpenzimeve (HHI). Klikoni një kolonë për
          të renditur sipas saj.
        </p>
      </header>

      <div className="flex flex-wrap items-center gap-3 text-sm">
        <label htmlFor="inst-min" className="text-muted">
          Vetëm me të paktën
        </label>
        <div className="w-36">
          <Select
            id="inst-min"
            className="h-8 py-1"
            value={String(min)}
            onChange={(e) => set("min", e.target.value, "10")}
          >
            {MIN_OPTIONS.map((m) => (
              <option key={m} value={m}>
                {m} tenderë
              </option>
            ))}
          </Select>
        </div>
        {q.data && <span className="text-muted">{formatNumber(q.data.items.length)} institucione</span>}
      </div>

      {q.isError && <Alert tone="danger">{q.error.message}</Alert>}
      <Card className="overflow-hidden">
        {q.isPending ? (
          <PageLoader />
        ) : (
          q.data && (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[820px] text-left text-sm">
                <thead className="border-b border-border text-xs text-muted">
                  <tr>
                    <th className="px-4 py-2 font-medium">#</th>
                    <th className="px-4 py-2 font-medium">
                      <button type="button" onClick={() => set("rendit", "name", "avg_score")} className="hover:text-text">
                        Institucioni
                      </button>
                    </th>
                    {COLUMNS.map((c) => (
                      <th key={c.key} className="px-4 py-2 text-right font-medium" title={c.title}>
                        <button
                          type="button"
                          onClick={() => set("rendit", c.key, "avg_score")}
                          className={cx(
                            "inline-flex items-center gap-1 hover:text-text",
                            sort === c.key && "text-text",
                          )}
                          aria-pressed={sort === c.key}
                        >
                          {c.label}
                          {sort === c.key && <ArrowDown className="size-3" aria-hidden="true" />}
                        </button>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {q.data.items.map((r, idx) => (
                    <tr key={r.id} className="hover:bg-surface-2/50">
                      <td className="px-4 py-2.5 text-xs text-muted tabular-nums">{idx + 1}</td>
                      <td className="px-4 py-2.5">
                        <Link to={`/institucionet/${r.id}`} className="font-medium text-primary underline-offset-2 hover:underline">
                          {r.name}
                        </Link>
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums">{formatNumber(r.tenders)}</td>
                      <td className="px-4 py-2.5 text-right font-medium tabular-nums">{formatNumber(r.avg_score, 1)}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums">{formatPercent(r.high_share)}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums">{formatPercent(r.single_bid_share)}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums">{formatNumber(r.hhi, 2)}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums" title={r.top1?.name ?? undefined}>
                        {formatPercent(r.top1_share)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        )}
      </Card>
      <p className="text-xs text-muted">
        Rreziku mesatar: rezultati është renditje brenda nënsektorit, prandaj mesatarja e të gjithë
        tenderëve është rreth 50. HHI: shuma e katrorëve të pjesëve të furnitorëve (1 = një furnitor
        i vetëm). Institucionet me pak tenderë kanë mesatare të paqëndrueshme.
      </p>
    </div>
  );
}

export function InstitutionDetailPage() {
  const { id } = useParams();
  const q = useQuery({
    queryKey: ["institution", id],
    queryFn: () => api<InstitutionDetail>(`/api/institutions/${id}`),
  });
  const tenders = useQuery({
    queryKey: ["tenders", "institution", id],
    queryFn: () => api<SearchResult>(`/api/tenders?institution=${id}&page_size=10`),
  });
  if (q.isPending) return <PageLoader />;
  if (q.isError)
    return (
      <Alert tone="danger" title="Institucioni nuk u ngarkua">
        {q.error.message}
      </Alert>
    );
  const i = q.data;
  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <Link to="/institucionet" className="inline-flex items-center gap-1 text-sm text-muted hover:text-text">
          <ArrowLeft className="size-4" aria-hidden="true" />
          Institucionet
        </Link>
        <p className="text-sm text-muted">Institucion blerës · {i.city ?? MISSING}</p>
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h1 className="text-2xl font-semibold tracking-tight">{i.name}</h1>
          <Link
            to={NETWORK_LINK.institution(i.id)}
            className="inline-flex items-center gap-1.5 text-sm text-primary underline-offset-2 hover:underline"
          >
            <Network className="size-4" aria-hidden="true" />
            Shiko në rrjet
          </Link>
        </div>
      </header>

      <section aria-label="Përmbledhje" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile
          label="Renditja sipas rrezikut"
          value={i.rank ? `${i.rank} / ${i.ranked}` : MISSING}
          hint="ndër institucionet me ≥ 10 tenderë"
        />
        <StatTile label="Tenderë" value={formatNumber(i.tenders)} hint={formatLek(i.value)} />
        <StatTile label="Me një ofertues" value={formatPercent(i.single_bid_share)} />
        <StatTile
          label="Përqendrimi (HHI)"
          value={formatNumber(i.hhi, 2)}
          hint={i.effective_suppliers ? `≈ ${formatNumber(i.effective_suppliers, 1)} furnitorë efektivë` : undefined}
        />
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <RiskOverviewCard
          risk={i.risk}
          title="Rreziku i tenderëve"
          description="Nivelet dhe treguesit e modelit v2 për tenderët e këtij institucioni."
          filter={{ institution: i.id }}
        />
        <SectionCard title="Tenderët sipas vitit" description="Numri i tenderëve të shpallur çdo vit.">
          <YearChart rows={i.by_year} noun="Tenderë" />
        </SectionCard>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <SectionCard
          title="Furnitorët kryesorë"
          description="Pjesa e secilit në vlerën e tenderëve të institucionit."
        >
          <BarList
            max={1}
            items={i.suppliers.map((s) => ({
              key: s.id,
              label: s.name,
              value: s.share ?? 0,
              display: formatPercent(s.share, 1),
              sub: `${formatNumber(s.wins)} fitore · ${formatLek(s.value)}`,
              to: `/kompanite/${s.id}`,
            }))}
          />
        </SectionCard>
        <div className="space-y-6">
          <SectionCard
            title="Rotacion i mundshëm"
            description="Çifte furnitorësh që fitojnë me radhë te ky institucion."
          >
            <RotationList pairs={i.rotation} />
          </SectionCard>
          <SectionCard title="Ankesat në KPP">
            <p className="text-sm">
              {formatNumber(i.appeals.total)} ankesa, nga të cilat{" "}
              <strong>{formatNumber(i.appeals.upheld)}</strong> të pranuara.
            </p>
          </SectionCard>
        </div>
      </div>

      <SectionCard
        title="Tenderët me rrezikun më të lartë"
        action={
          <Link
            to={searchLink({ institution: i.id })}
            className="text-sm text-primary underline-offset-2 hover:underline"
          >
            Të gjithë ({formatNumber(i.tenders)}) →
          </Link>
        }
      >
        {tenders.data ? (
          <div className="-mx-5 -my-4">
            <TenderTable items={tenders.data.items} hideInstitution />
          </div>
        ) : (
          <p className="text-sm text-muted">Duke u ngarkuar…</p>
        )}
      </SectionCard>
    </div>
  );
}
