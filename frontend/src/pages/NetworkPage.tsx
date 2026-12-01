import { useQuery } from "@tanstack/react-query";
import { Search, X } from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { NetworkGraph } from "../components/NetworkGraph";
import { Alert, EmptyState } from "../components/ui/Alert";
import { Card, CardHeader } from "../components/ui/Card";
import { cx } from "../components/ui/cx";
import { PageLoader, Spinner } from "../components/ui/Spinner";
import { api, ApiError } from "../lib/api";
import { formatLek, formatNumber, formatPercent, MISSING } from "../lib/format";
import {
  communityColor,
  communityLabel,
  type CompanyDetail,
  type ConcentrationRow,
  type Counterpart,
  type InstitutionDetail,
  type NetworkGraph as Graph,
  type NetworkSummary,
  type RotationPair,
} from "../lib/network";

const DISCLAIMER = "Rezultati tregon sinjale rreziku, jo provë korrupsioni.";

type Rotation = NonNullable<NetworkSummary["config"]>["rotation"];

function formatP(p: number): string {
  return p < 0.001 ? "< 0,001" : formatNumber(p, 3);
}

/** Why a candidate pair is not flagged, in plain words. */
function failedCriteria(p: RotationPair, t: Rotation | undefined): string[] {
  if (!t) return [];
  const out: string[] = [];
  if (p.contested_bids > t.max_contested_bids)
    out.push(
      `konkurrojnë vërtet me njëra-tjetrën te ky institucion (${p.contested_bids} tenderë, secila fiton ndonjëherë)`,
    );
  if (p.alternation < t.min_alternation)
    out.push(`nuk fitojnë me radhë (${formatPercent(p.alternation)})`);
  if (p.p_chance > t.max_p_chance)
    out.push(`modeli mund të jetë rastësi (p = ${formatP(p.p_chance)})`);
  return out;
}

function CommunityDot({ id }: { id: number | null | undefined }) {
  return (
    <span
      className="inline-block size-2.5 shrink-0 rounded-full"
      style={{ background: communityColor(id) }}
      aria-hidden="true"
    />
  );
}

function Stat({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="text-sm font-medium tabular-nums">{value}</dd>
    </div>
  );
}

function LinkButton({ onClick, children }: { onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="text-left text-primary underline-offset-2 hover:underline"
    >
      {children}
    </button>
  );
}

function CounterpartList({
  title,
  items,
  prefix,
  onSelect,
}: {
  title: string;
  items: Counterpart[];
  prefix: "i" | "c";
  onSelect: (id: string) => void;
}) {
  if (items.length === 0) return null;
  return (
    <div className="space-y-2">
      <p className="text-xs font-medium text-muted">{title}</p>
      <ul className="space-y-2">
        {items.map((x) => (
          <li key={x.id} className="text-sm">
            <div className="flex items-baseline justify-between gap-2">
              <LinkButton onClick={() => onSelect(`${prefix}:${x.id}`)}>{x.name}</LinkButton>
              <span className="shrink-0 text-xs text-muted tabular-nums">
                {formatPercent(x.share)}
              </span>
            </div>
            <div className="mt-1 h-1.5 rounded-full bg-surface-2">
              <div
                className="h-1.5 rounded-full bg-primary"
                style={{ width: `${Math.round((x.share ?? 0) * 100)}%` }}
              />
            </div>
            <p className="mt-0.5 text-xs text-muted">
              {formatNumber(x.wins)} fitore · {formatLek(x.value)}
            </p>
          </li>
        ))}
      </ul>
    </div>
  );
}

function PairList({
  pairs,
  self,
  onSelect,
}: {
  pairs: RotationPair[];
  self?: number;
  onSelect: (id: string) => void;
}) {
  const flagged = pairs.filter((p) => p.flagged);
  if (flagged.length === 0)
    return <p className="text-xs text-muted">Asnjë çift me rotacion të mundshëm.</p>;
  return (
    <ul className="space-y-2 text-sm">
      {flagged.map((p) => {
        const other = self === p.company_a.id ? p.company_b : self === p.company_b.id ? p.company_a : null;
        return (
          <li key={p.id} className="rounded-lg bg-warning-bg px-3 py-2 text-warning">
            {other ? (
              <LinkButton onClick={() => onSelect(`c:${other.id}`)}>me {other.name}</LinkButton>
            ) : (
              <span>
                {p.company_a.name} dhe {p.company_b.name}
              </span>
            )}
            <p className="text-xs text-text/80">
              {p.institution.name} · {p.subsector.name} · {p.wins_a} + {p.wins_b} fitore
            </p>
          </li>
        );
      })}
    </ul>
  );
}

function Details({
  selectedId,
  onSelect,
}: {
  selectedId: string | null;
  onSelect: (id: string) => void;
}) {
  const [kind, raw] = selectedId?.split(":") ?? [];
  const path = kind === "i" ? "institutions" : "companies";
  const detail = useQuery({
    queryKey: ["network", path, raw],
    queryFn: () => api<CompanyDetail | InstitutionDetail>(`/api/network/${path}/${raw}`),
    enabled: !!selectedId,
  });

  if (!selectedId)
    return (
      <EmptyState title="Asnjë nyje e zgjedhur">
        Klikoni një institucion (katror) ose një kompani (rreth) në rrjet për të parë detajet.
      </EmptyState>
    );
  if (detail.isPending)
    return (
      <div className="flex items-center justify-center p-8 text-muted">
        <Spinner />
      </div>
    );
  if (detail.isError)
    return (
      <div className="p-4">
        <Alert tone="danger">{detail.error.message}</Alert>
      </div>
    );

  const d = detail.data;
  if (d.kind === "company") {
    const s = d.signals;
    return (
      <div className="space-y-4 p-5">
        <div>
          <p className="text-xs text-muted">Kompani · NIPT {d.nipt ?? MISSING}</p>
          <h3 className="font-semibold">{d.name}</h3>
          <p className="mt-1 flex items-center gap-1.5 text-xs text-muted">
            <CommunityDot id={s?.community} /> {communityLabel(s?.community)}
          </p>
          <Link
            to={`/kompanite/${d.id}`}
            className="mt-2 inline-block text-sm text-primary underline-offset-2 hover:underline"
          >
            Profili i kompanisë →
          </Link>
        </div>
        {s && (
          <dl className="grid grid-cols-2 gap-3">
            <Stat label="Fitore" value={formatNumber(s.wins)} />
            <Stat label="Oferta" value={formatNumber(s.bids)} />
            <Stat label="Vlera e fituar" value={formatLek(s.total_value)} />
            <Stat label="Institucione blerëse" value={formatNumber(s.n_buyers)} />
            <Stat label="Pjesa më e madhe te një blerës" value={formatPercent(s.top_buyer_share)} />
            <Stat label="Konkurrentë të ndryshëm" value={formatNumber(s.n_co_bidders)} />
          </dl>
        )}
        <CounterpartList
          title="Blerësit kryesorë (pjesa e shpenzimeve të blerësit)"
          items={d.buyers}
          prefix="i"
          onSelect={onSelect}
        />
        <div className="space-y-2">
          <p className="text-xs font-medium text-muted">Rotacion i mundshëm</p>
          <PairList pairs={d.rotation} self={d.id} onSelect={onSelect} />
        </div>
        <div className="space-y-1 border-t border-border pt-3 text-sm">
          {!d.owner_data.available ? (
            <p className="text-xs text-muted">
              <span className="font-medium text-text">Pronar i përbashkët: </span>nuk ka të dhëna.
            </p>
          ) : d.shared_owner_with.length === 0 ? (
            <p className="text-xs text-muted">
              <span className="font-medium text-text">Pronar i përbashkët: </span>me asnjë kompani
              tjetër.
            </p>
          ) : (
            <>
              <p className="font-medium">Pronar i përbashkët me:</p>
              <ul className="space-y-1">
                {d.shared_owner_with.map((x) => (
                  <li key={x.id}>
                    <LinkButton onClick={() => onSelect(`c:${x.id}`)}>{x.name}</LinkButton>
                    {x.cobids > 0 && (
                      <span className="ml-2 rounded bg-warning-bg px-1.5 py-0.5 text-xs text-warning">
                        ofertuan kundër njëra-tjetrës në {formatNumber(x.cobids)}{" "}
                        {x.cobids === 1 ? "tender" : "tenderë"}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      </div>
    );
  }

  const s = d.signals;
  return (
    <div className="space-y-4 p-5">
      <div>
        <p className="text-xs text-muted">Institucion{d.city ? ` · ${d.city}` : ""}</p>
        <h3 className="font-semibold">{d.name}</h3>
        <p className="mt-1 flex items-center gap-1.5 text-xs text-muted">
          <CommunityDot id={s?.community} /> {communityLabel(s?.community)}
        </p>
        <Link
          to={`/institucionet/${d.id}`}
          className="mt-2 inline-block text-sm text-primary underline-offset-2 hover:underline"
        >
          Faqja e institucionit →
        </Link>
      </div>
      {s && (
        <dl className="grid grid-cols-2 gap-3">
          <Stat label="Tenderë" value={formatNumber(s.n_tenders)} />
          <Stat label="Furnitorë" value={formatNumber(s.n_suppliers)} />
          <Stat label="Shpenzimi" value={formatLek(s.total_value)} />
          <Stat label="Furnitori kryesor" value={formatPercent(s.top1_share)} />
          <Stat label={`${s.top_k} furnitorët kryesorë`} value={formatPercent(s.topk_share)} />
          <Stat
            label="HHI (furnitorë efektivë)"
            value={`${formatNumber(s.hhi, 2)} (${formatNumber(s.effective_suppliers, 1)})`}
          />
        </dl>
      )}
      <CounterpartList
        title="Furnitorët kryesorë (pjesa e shpenzimeve)"
        items={d.suppliers}
        prefix="c"
        onSelect={onSelect}
      />
      <div className="space-y-2">
        <p className="text-xs font-medium text-muted">Rotacion i mundshëm te ky institucion</p>
        <PairList pairs={d.rotation} onSelect={onSelect} />
      </div>
    </div>
  );
}

function RotationCard({
  rotation,
  onSelect,
}: {
  rotation: Rotation | undefined;
  onSelect: (id: string) => void;
}) {
  const flagged = useQuery({
    queryKey: ["network", "rotation", true],
    queryFn: () => api<RotationPair[]>("/api/network/rotation?flagged_only=true&limit=50"),
  });
  const none = flagged.data?.length === 0;
  const candidates = useQuery({
    queryKey: ["network", "rotation", false],
    queryFn: () => api<RotationPair[]>("/api/network/rotation?flagged_only=false&limit=8"),
    enabled: none,
  });
  const rows = none ? (candidates.data ?? []) : (flagged.data ?? []);

  return (
    <Card>
      <CardHeader
        title="Rotacion i mundshëm i ofertave"
        description={
          rotation
            ? `Dy kompani që fitojnë me radhë te i njëjti institucion (secila ≥ ${rotation.min_wins_each} herë, radhitje ≥ ${formatPercent(rotation.min_alternation)}) dhe atje nuk konkurrojnë vërtet me njëra-tjetrën: ose nuk ofertojnë në të njëjtin tender, ose njëra humbet gjithmonë ndaj tjetrës (ofertë mbuluese). Kjo nuk shpjegohet me rastësi (p ≤ ${formatNumber(rotation.max_p_chance, 2)}).`
            : undefined
        }
      />
      {flagged.isPending ? (
        <div className="flex justify-center p-6 text-muted">
          <Spinner />
        </div>
      ) : (
        <>
          {none && (
            <div className="px-5 pt-4">
              <Alert tone="info" title="Asnjë çift nuk i plotëson të gjitha kriteret">
                Më poshtë janë kandidatët më të fortë dhe arsyeja pse nuk shënohen.
              </Alert>
            </div>
          )}
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-muted">
                <tr className="border-b border-border">
                  <th className="px-5 py-2 font-medium">Kompanitë</th>
                  <th className="px-3 py-2 font-medium">Institucioni · nënsektori</th>
                  <th className="px-3 py-2 font-medium">Fitore</th>
                  <th className="px-3 py-2 font-medium">Radhitje</th>
                  <th className="px-3 py-2 font-medium">p (rastësi)</th>
                  <th className="px-5 py-2 font-medium">{none ? "Pse jo" : "Takime"}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {rows.map((p) => (
                  <tr key={p.id} className="align-top">
                    <td className="px-5 py-2">
                      <div className="flex flex-col">
                        <LinkButton onClick={() => onSelect(`c:${p.company_a.id}`)}>
                          {p.company_a.name}
                        </LinkButton>
                        <LinkButton onClick={() => onSelect(`c:${p.company_b.id}`)}>
                          {p.company_b.name}
                        </LinkButton>
                      </div>
                    </td>
                    <td className="px-3 py-2">
                      <LinkButton onClick={() => onSelect(`i:${p.institution.id}`)}>
                        {p.institution.name}
                      </LinkButton>
                      <p className="text-xs text-muted">{p.subsector.name}</p>
                    </td>
                    <td className="px-3 py-2 tabular-nums">
                      {p.wins_a} + {p.wins_b}
                      <p className="text-xs text-muted">nga {p.cell_tenders}</p>
                    </td>
                    <td className="px-3 py-2 tabular-nums">{formatPercent(p.alternation)}</td>
                    <td className="px-3 py-2 tabular-nums">{formatP(p.p_chance)}</td>
                    <td className="px-5 py-2 text-xs">
                      {none
                        ? failedCriteria(p, rotation).join("; ")
                        : p.cover_bids > 0
                          ? `${p.cover_bids} oferta mbuluese`
                          : "nuk takohen te ky institucion"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Card>
  );
}

function ConcentrationCard({ onSelect }: { onSelect: (id: string) => void }) {
  const rows = useQuery({
    queryKey: ["network", "concentration"],
    queryFn: () => api<ConcentrationRow[]>("/api/network/concentration?limit=10"),
  });
  return (
    <Card>
      <CardHeader
        title="Përqendrimi i shpenzimeve"
        description="Institucionet (me ≥ 5 tenderë) që shpenzojnë më shumë te pak furnitorë, sipas indeksit HHI (1 = një furnitor i vetëm)."
      />
      {rows.isPending ? (
        <div className="flex justify-center p-6 text-muted">
          <Spinner />
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-muted">
              <tr className="border-b border-border">
                <th className="px-5 py-2 font-medium">Institucioni</th>
                <th className="px-3 py-2 font-medium">Tenderë</th>
                <th className="px-3 py-2 font-medium">Furnitorë</th>
                <th className="px-3 py-2 font-medium">Furnitori kryesor</th>
                <th className="px-3 py-2 font-medium">Top 3</th>
                <th className="px-5 py-2 font-medium">HHI</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {(rows.data ?? []).map((r) => (
                <tr key={r.institution.id} className="align-top">
                  <td className="px-5 py-2">
                    <span className="flex items-center gap-2">
                      <CommunityDot id={r.community} />
                      <LinkButton onClick={() => onSelect(`i:${r.institution.id}`)}>
                        {r.institution.name}
                      </LinkButton>
                    </span>
                  </td>
                  <td className="px-3 py-2 tabular-nums">{formatNumber(r.n_tenders)}</td>
                  <td className="px-3 py-2 tabular-nums">{formatNumber(r.n_suppliers)}</td>
                  <td className="px-3 py-2">
                    {r.top1.id !== null ? (
                      <LinkButton onClick={() => onSelect(`c:${r.top1.id}`)}>
                        {r.top1.name}
                      </LinkButton>
                    ) : (
                      MISSING
                    )}
                    <p className="text-xs text-muted tabular-nums">{formatPercent(r.top1.share)}</p>
                  </td>
                  <td className="px-3 py-2 tabular-nums">{formatPercent(r.topk_share)}</td>
                  <td className="px-5 py-2 tabular-nums">{formatNumber(r.hhi, 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

export function NetworkPage() {
  const summary = useQuery({
    queryKey: ["network", "summary"],
    queryFn: () => api<NetworkSummary>("/api/network/summary"),
  });
  const graph = useQuery({
    queryKey: ["network", "graph"],
    queryFn: () => api<Graph>("/api/network/graph"),
    enabled: summary.data?.computed === true,
  });
  // The selected node lives in the URL (?nyje=c:12), so other pages can link to it.
  const [sp, setSp] = useSearchParams();
  const nyje = sp.get("nyje");
  const selected = nyje && /^[ic]:\d+$/.test(nyje) ? nyje : null;
  const setSelected = (id: string | null) => {
    const next = new URLSearchParams(sp);
    if (id) next.set("nyje", id);
    else next.delete("nyje");
    setSp(next, { replace: true });
  };
  const [community, setCommunity] = useState<number | null>(null);
  const [query, setQuery] = useState("");

  const nodesById = useMemo(
    () => new Map((graph.data?.nodes ?? []).map((n) => [n.id, n])),
    [graph.data],
  );
  const matches = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (q.length < 2) return [];
    return (graph.data?.nodes ?? []).filter((n) => n.name.toLowerCase().includes(q)).slice(0, 6);
  }, [graph.data, query]);

  const select = (id: string) => {
    setSelected(id);
    const n = nodesById.get(id);
    if (community !== null && n && n.community !== community) setCommunity(null);
  };

  if (summary.isPending) return <PageLoader />;
  if (summary.isError)
    return (
      <Alert tone="danger" title="Rrjeti nuk u ngarkua">
        {summary.error.message}
      </Alert>
    );

  const s = summary.data;
  const owner = s.owner_data;
  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">Rrjeti</h1>
        <p className="max-w-3xl text-sm text-muted">
          Kush fiton te kush. Çdo vijë lidh një institucion me një kompani që ka fituar të paktën
          një tender prej tij. Ngjyrat janë grupet (komunitetet) që gjen metoda Louvain: institucione
          dhe kompani që punojnë shumë më shumë me njëri-tjetrin se me pjesën tjetër të rrjetit.
        </p>
      </header>

      {!s.computed || !s.stats ? (
        <Alert tone="info" title="Rrjeti nuk është llogaritur ende">
          Ekzekutoni <code>python -m app.graph.run</code> në backend pasi të jenë ngarkuar të
          dhënat sintetike.
        </Alert>
      ) : (
        <>
          {owner && !owner.available && (
            <Alert tone="info" title="Pa të dhëna për pronarët">
              {owner.note}
            </Alert>
          )}

          <section aria-label="Përmbledhje e rrjetit" className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            {[
              { label: "Grupe (komunitete)", value: formatNumber(s.stats.communities) },
              { label: "Modulariteti", value: formatNumber(s.stats.modularity, 2) },
              {
                label: "Lidhje institucion–kompani",
                value: formatNumber(s.stats.edges),
              },
              {
                label: "Çifte me rotacion të mundshëm",
                value: formatNumber(s.stats.flagged_pairs),
              },
              {
                label: "Kompani me pronar të përbashkët",
                value: `${formatNumber(s.stats.shared_owner_pairs ?? 0)} çifte`,
                note: `${formatNumber(s.stats.shared_owner_cobid_tenders ?? 0)} tenderë ku ofertojnë kundër njëra-tjetrës`,
              },
            ].map((x) => (
              <Card key={x.label} className="p-4">
                <p className="text-sm text-muted">{x.label}</p>
                <p className="mt-2 text-2xl font-semibold tabular-nums">{x.value}</p>
                {"note" in x && <p className="mt-1 text-xs text-muted">{x.note}</p>}
              </Card>
            ))}
          </section>

          <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_22rem]">
            <Card className="min-w-0">
              <CardHeader
                title="Rrjeti kompani–institucion"
                description="Katror = institucion, rreth = kompani; madhësia = numri i fitoreve; vijë e ndërprerë portokalli = pronar i përbashkët. Zgjidhni një grup për ta zmadhuar."
              />
              <div className="space-y-3 px-5 pt-4">
                <div className="flex flex-wrap gap-2" role="group" aria-label="Grupet">
                  <button
                    type="button"
                    onClick={() => setCommunity(null)}
                    aria-pressed={community === null}
                    className={cx(
                      "rounded-full border px-3 py-1 text-xs",
                      community === null
                        ? "border-text bg-surface-2 text-text"
                        : "border-border text-muted hover:bg-surface-2",
                    )}
                  >
                    Të gjitha
                  </button>
                  {(graph.data?.communities ?? []).map((c) => (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => {
                        setCommunity(community === c.id ? null : c.id);
                        setSelected(null);
                      }}
                      aria-pressed={community === c.id}
                      title={`${c.institutions} institucione, ${c.companies} kompani; ${formatPercent(c.share_of_wins)} e fitoreve brenda grupit`}
                      className={cx(
                        "flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs",
                        community === c.id
                          ? "border-text bg-surface-2 text-text"
                          : "border-border text-muted hover:bg-surface-2",
                      )}
                    >
                      <CommunityDot id={c.id} />
                      {communityLabel(c.id)}
                      <span className="tabular-nums">({c.size})</span>
                    </button>
                  ))}
                </div>
                <div className="relative max-w-sm">
                  <Search className="pointer-events-none absolute top-2.5 left-3 size-4 text-muted" aria-hidden="true" />
                  <input
                    type="search"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Kërko institucion ose kompani"
                    aria-label="Kërko institucion ose kompani"
                    className="w-full rounded-lg border border-border bg-surface py-2 pr-3 pl-9 text-sm"
                  />
                  {matches.length > 0 && (
                    <ul className="absolute z-10 mt-1 w-full overflow-hidden rounded-lg border border-border bg-surface shadow-lg">
                      {matches.map((n) => (
                        <li key={n.id}>
                          <button
                            type="button"
                            onClick={() => {
                              select(n.id);
                              setQuery("");
                            }}
                            className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-surface-2"
                          >
                            <CommunityDot id={n.community} />
                            {n.name}
                            <span className="ml-auto text-xs text-muted">
                              {n.kind === "institution" ? "institucion" : "kompani"}
                            </span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
              <div className="px-2 pb-2 text-text">
                {graph.isPending ? (
                  <PageLoader label="Duke ngarkuar rrjetin…" />
                ) : graph.isError ? (
                  <div className="p-4">
                    <Alert tone="danger">
                      {graph.error instanceof ApiError ? graph.error.message : "Gabim"}
                    </Alert>
                  </div>
                ) : (
                  <NetworkGraph
                    graph={graph.data}
                    selectedId={selected}
                    community={community}
                    onSelect={select}
                  />
                )}
              </div>
            </Card>

            <Card className="h-fit lg:sticky lg:top-6">
              <CardHeader
                title="Detajet"
                action={
                  selected && (
                    <button
                      type="button"
                      onClick={() => setSelected(null)}
                      aria-label="Hiq zgjedhjen"
                      className="rounded-lg p-1 text-muted hover:bg-surface-2"
                    >
                      <X className="size-4" />
                    </button>
                  )
                }
              />
              <Details selectedId={selected} onSelect={select} />
            </Card>
          </div>

          <RotationCard rotation={s.config?.rotation} onSelect={select} />
          <ConcentrationCard onSelect={select} />

          <p className="text-xs text-muted">
            {DISCLAIMER} Versioni i rrjetit: <code>{s.model_version}</code>. Këta tregues nuk
            ndryshojnë rezultatin e rrezikut (v1); do të përdoren në versionin e ardhshëm të modelit.
          </p>
        </>
      )}
    </div>
  );
}
