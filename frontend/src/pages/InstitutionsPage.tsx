import { useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowLeft, Network } from "lucide-react";
import { Link, useParams, useSearchParams } from "react-router";
import { BarList, StatTile } from "../components/charts";
import { RiskOverviewCard, RotationGroupList, RotationList, SectionCard, YearChart } from "../components/Profile";
import { TenderTable } from "../components/TenderTable";
import { Term } from "../components/Term";
import { Sparkline, TrendSection } from "../components/Trends";
import { Alert } from "../components/ui/Alert";
import { PageHeader } from "../components/ui/Card";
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
import { describeJumps, ruleDetail, type TrendRule } from "../lib/trends";
import { useWide } from "../lib/useMediaQuery";

/** Sortable columns. A technical term gets its tooltip next to the sort button, never
 * inside it (a button may not contain another button). */
const COLUMNS: { key: string; label: string; term?: string; title: string }[] = [
  { key: "tenders", label: "Tenderë", title: "Numri i tenderëve" },
  { key: "avg_score", label: "Rreziku mesatar", title: "Mesatarja e rezultatit (0–100)" },
  { key: "high_share", label: "Rrezik i lartë", title: "Pjesa e tenderëve me rrezik të lartë" },
  { key: "single_bid_share", label: "Një ofertues", title: "Pjesa e tenderëve me vetëm një ofertues" },
  { key: "hhi", label: "HHI", term: "HHI", title: "Përqendrimi i shpenzimeve te furnitorët (0–1)" },
  { key: "top1_share", label: "Furnitori kryesor", title: "Pjesa e vlerës që merr furnitori më i madh" },
];

const MIN_OPTIONS = [1, 10, 30, 100];

const SORT_LABELS: Record<string, string> = {
  avg_score: "Rreziku mesatar",
  tenders: "Tenderë",
  high_share: "Rrezik i lartë",
  single_bid_share: "Një ofertues",
  hhi: "HHI",
  top1_share: "Furnitori kryesor",
  name: "Emri",
};

export function InstitutionsPage() {
  const [sp, setSp] = useSearchParams();
  const wide = useWide();
  const sort = sp.get("rendit") ?? "avg_score";
  const min = Number(sp.get("min") ?? "10") || 10;
  const rising = sp.get("rritje") === "1";
  const q = useQuery({
    queryKey: ["institutions", sort, min, rising],
    queryFn: () =>
      api<{ items: InstitutionRow[]; model_version: string | null; recent_from: number | null; rule: TrendRule }>(
        `/api/institutions?sort=${sort}&min_tenders=${min}${rising ? "&jump=true" : ""}`,
      ),
  });
  const set = (k: string, v: string, dflt: string) => {
    const next = new URLSearchParams(sp);
    if (v === dflt) next.delete(k);
    else next.set(k, v);
    setSp(next);
  };

  return (
    <div className="space-y-8">
      <PageHeader title="Institucionet">
        Blerësit, të renditur sipas rrezikut mesatar të tenderëve të tyre. Klikoni një kolonë për të renditur
        sipas saj.
      </PageHeader>

      <div className="flex flex-wrap items-center gap-3 border-t-[3px] border-rule pt-4 text-base">
        <label htmlFor="inst-min" className="font-semibold">
          Vetëm me të paktën
        </label>
        <div className="w-40">
          <Select id="inst-min" value={String(min)} onChange={(e) => set("min", e.target.value, "10")}>
            {MIN_OPTIONS.map((m) => (
              <option key={m} value={m}>
                {m} tenderë
              </option>
            ))}
          </Select>
        </div>
        {!wide && (
          <>
            <label htmlFor="inst-sort" className="font-semibold">
              Renditja
            </label>
            <div className="w-48">
              <Select id="inst-sort" value={sort} onChange={(e) => set("rendit", e.target.value, "avg_score")}>
                {Object.entries(SORT_LABELS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </Select>
            </div>
          </>
        )}
        <label className="inline-flex items-center gap-2 font-semibold">
          <input
            type="checkbox"
            className="size-4 accent-current"
            checked={rising}
            onChange={(e) => set("rritje", e.target.checked ? "1" : "", "")}
          />
          Me rritje të dukshme
        </label>
        {q.data && <span className="text-muted">{formatNumber(q.data.items.length)} institucione</span>}
      </div>

      {rising && q.data && (
        <p className="max-w-measure text-sm text-muted" data-testid="rising-note">
          Vetëm institucionet me një vit të{" "}
          <Term t="vit i pazakontë" text={ruleDetail(q.data.rule)}>
            pazakontë
          </Term>{" "}
          që nga {q.data.recent_from ?? "—"}: një tregues (rreziku, një ofertues, furnitori kryesor ose numri i
          tenderëve) doli qartë mbi nivelin e zakonshëm të vetë institucionit.
        </p>
      )}
      {q.isError && <Alert tone="danger">{q.error.message}</Alert>}
      {q.isPending ? (
        <PageLoader />
      ) : (
        q.data &&
        (wide ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-base">
              <thead className="border-b-2 border-rule text-sm text-muted">
                <tr>
                  <th className="py-2.5 pr-3 font-semibold">#</th>
                  <th className="px-3 py-2.5 font-semibold">
                    <button type="button" onClick={() => set("rendit", "name", "avg_score")} className="hover:text-text">
                      Institucioni
                    </button>
                  </th>
                  <th className="px-3 py-2.5 font-semibold" title="Rreziku mesatar për çdo vit, shkalla 0–100">
                    Rreziku sipas vitit
                  </th>
                  {COLUMNS.map((c) => (
                    <th key={c.key} className="px-3 py-2.5 text-right font-semibold" title={c.title}>
                      <button
                        type="button"
                        onClick={() => set("rendit", c.key, "avg_score")}
                        className={cx("inline-flex items-center gap-1 hover:text-text", sort === c.key && "text-text")}
                        aria-pressed={sort === c.key}
                      >
                        {c.label}
                        {sort === c.key && <ArrowDown className="size-3.5" aria-hidden="true" />}
                      </button>
                      {c.term && (
                        <span className="ml-1">
                          <Term t={c.term}>?</Term>
                        </span>
                      )}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {q.data.items.map((r, idx) => (
                  <tr key={r.id} className="hover:bg-surface">
                    <td className="py-3 pr-3 text-muted">{idx + 1}</td>
                    <td className="px-3 py-3">
                      <Link to={`/institucionet/${r.id}`} className="font-semibold hover:underline">
                        {r.name}
                      </Link>
                      <JumpNote r={r} />
                    </td>
                    <td className="px-3 py-3">
                      <Sparkline points={r.trend ?? []} />
                    </td>
                    <td className="px-3 py-3 text-right">{formatNumber(r.tenders)}</td>
                    <td className="px-3 py-3 text-right font-bold">{formatNumber(r.avg_score, 1)}</td>
                    <td className="px-3 py-3 text-right">{formatPercent(r.high_share)}</td>
                    <td className="px-3 py-3 text-right">{formatPercent(r.single_bid_share)}</td>
                    <td className="px-3 py-3 text-right">{formatNumber(r.hhi, 2)}</td>
                    <td className="px-3 py-3 text-right" title={r.top1?.name ?? undefined}>
                      {formatPercent(r.top1_share)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <ol className="divide-y divide-border border-t-2 border-rule">
            {q.data.items.map((r, idx) => (
              <li key={r.id} className="grid grid-cols-[2rem_minmax(0,1fr)_auto] items-baseline gap-x-3 py-3.5">
                <span className="text-muted">{idx + 1}</span>
                <Link to={`/institucionet/${r.id}`} className="font-semibold hover:underline">
                  {r.name}
                </Link>
                <span className="text-xl font-extrabold">{formatNumber(r.avg_score, 1)}</span>
                <p className="col-start-2 col-end-4 text-sm text-muted">
                  {formatNumber(r.tenders)} tenderë · {formatPercent(r.high_share)} rrezik i lartë ·{" "}
                  {formatPercent(r.single_bid_share)} një ofertues · HHI {formatNumber(r.hhi, 2)}
                </p>
                <div className="col-start-2 col-end-4 mt-1.5">
                  <Sparkline points={r.trend ?? []} />
                  <JumpNote r={r} />
                </div>
              </li>
            ))}
          </ol>
        ))
      )}
      <p className="max-w-measure text-sm text-muted">
        Rreziku mesatar: rezultati është renditje brenda nënsektorit, prandaj mesatarja e të gjithëve është rreth 50.
        Institucionet me pak tenderë kanë mesatare të paqëndrueshme. Vija e vogël: rreziku mesatar për çdo vit
        (vija me pika = 50); pikat gri janë vite me pak tenderë, pikat e kuqe vite të pazakonta.
      </p>
    </div>
  );
}

/** "▲ 2024: rreziku" under a name, when the institution has a recent unusual year. */
function JumpNote({ r }: { r: InstitutionRow }) {
  if (!r.recent_jumps?.length) return null;
  return (
    <p className="mt-0.5 text-sm text-risk">
      <span aria-hidden="true">▲ </span>
      <span className="sr-only">Vit i pazakontë: </span>
      {describeJumps(r.recent_jumps)}
    </p>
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
    <div className="space-y-14">
      <PageHeader
        kicker={
          <span className="flex flex-wrap items-center gap-x-2">
            <Link to="/institucionet" className="inline-flex items-center gap-1 hover:text-text">
              <ArrowLeft className="size-4" aria-hidden="true" /> Institucionet
            </Link>
            <span aria-hidden="true">·</span> Institucion blerës · {i.city ?? MISSING}
          </span>
        }
        title={i.name}
        action={
          <Link to={NETWORK_LINK.institution(i.id)} className="link inline-flex items-center gap-1.5 font-semibold">
            <Network className="size-4" aria-hidden="true" /> Shiko në rrjet
          </Link>
        }
      />

      <section aria-label="Përmbledhje" className="grid grid-cols-2 gap-6 lg:grid-cols-4">
        <StatTile
          label="Renditja sipas rrezikut"
          value={i.rank ? `${i.rank} / ${i.ranked}` : MISSING}
          hint="ndër institucionet me ≥ 10 tenderë"
        />
        <StatTile label="Tenderë" value={i.tenders} hint={formatLek(i.value)} />
        <StatTile label="Me një ofertues" value={formatPercent(i.single_bid_share)} />
        <StatTile
          label={
            <>
              Përqendrimi (<Term t="HHI" />)
            </>
          }
          value={formatNumber(i.hhi, 2)}
          hint={i.effective_suppliers ? `≈ ${formatNumber(i.effective_suppliers, 1)} furnitorë efektivë` : undefined}
        />
      </section>

      <div className="grid gap-12 lg:grid-cols-2">
        <RiskOverviewCard
          risk={i.risk}
          title="Rreziku i tenderëve"
          description="Nivelet dhe sinjalet e tenderëve të këtij institucioni."
          filter={{ institution: i.id }}
        />
        <SectionCard title="Tenderët sipas vitit" description="Sa tenderë shpalli çdo vit.">
          <YearChart rows={i.by_year} noun="Tenderë" />
        </SectionCard>
      </div>

      <TrendSection institutionId={i.id} />

      <div className="grid gap-12 lg:grid-cols-2">
        <SectionCard title="Furnitorët kryesorë" description="Pjesa e secilit në vlerën e tenderëve.">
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
        <div className="space-y-12">
          <SectionCard
            title="Rotacion i mundshëm"
            description="Furnitorë që fitojnë me radhë te ky institucion."
          >
            {i.rotation_groups ? (
              <RotationGroupList groups={i.rotation_groups} />
            ) : (
              <RotationList pairs={i.rotation} />
            )}
          </SectionCard>
          <SectionCard title="Ankesat në KPP">
            <p className="text-base">
              {formatNumber(i.appeals.total)} ankesa, nga të cilat{" "}
              <strong>{formatNumber(i.appeals.upheld)}</strong> të pranuara.
            </p>
          </SectionCard>
        </div>
      </div>

      <SectionCard
        title="Tenderët me rrezikun më të lartë"
        action={
          <Link to={searchLink({ institution: i.id })} className="link text-base font-semibold">
            Të gjithë ({formatNumber(i.tenders)})
          </Link>
        }
      >
        {tenders.data ? (
          <TenderTable items={tenders.data.items} hideInstitution />
        ) : (
          <p className="text-base text-muted">Duke u ngarkuar…</p>
        )}
      </SectionCard>
    </div>
  );
}
