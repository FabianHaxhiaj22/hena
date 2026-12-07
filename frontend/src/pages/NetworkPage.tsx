import { useQuery } from "@tanstack/react-query";
import { Search, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { StatTile } from "../components/charts";
import { NetworkGraph, NetworkLegend } from "../components/NetworkGraph";
import { Term } from "../components/Term";
import { Alert, EmptyState } from "../components/ui/Alert";
import { PageHeader, SectionHead } from "../components/ui/Card";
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
  type RotationGroup,
  type RotationGroupList,
  type RotationPair,
} from "../lib/network";
import { useWide } from "../lib/useMediaQuery";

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
      className="inline-block size-3 shrink-0 rounded-full"
      style={{ background: communityColor(id) }}
      aria-hidden="true"
    />
  );
}

function Stat({ label, value }: { label: React.ReactNode; value: React.ReactNode }) {
  return (
    <div>
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="text-base font-semibold">{value}</dd>
    </div>
  );
}

function LinkButton({ onClick, children }: { onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="link text-left"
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
      <p className="text-sm font-semibold text-muted">{title}</p>
      <ul className="space-y-2">
        {items.map((x) => (
          <li key={x.id} className="text-base">
            <div className="flex items-baseline justify-between gap-2">
              <LinkButton onClick={() => onSelect(`${prefix}:${x.id}`)}>{x.name}</LinkButton>
              <span className="shrink-0 text-sm font-semibold">
                {formatPercent(x.share)}
              </span>
            </div>
            <div className="mt-1 h-1.5 bg-track">
              <div
                className="h-1.5 bg-chart"
                style={{ width: `${Math.round((x.share ?? 0) * 100)}%` }}
              />
            </div>
            <p className="mt-0.5 text-sm text-muted">
              {formatNumber(x.wins)} fitore · {formatLek(x.value)}
            </p>
          </li>
        ))}
      </ul>
    </div>
  );
}

function GroupList({
  groups,
  self,
  onSelect,
}: {
  groups: RotationGroup[];
  self?: number;
  onSelect: (id: string) => void;
}) {
  if (groups.length === 0)
    return <p className="text-sm text-muted">Asnjë grup me rotacion të mundshëm.</p>;
  return (
    <ul className="space-y-2 text-base">
      {groups.map((g) => (
        <li key={g.id} className="border-l-4 border-risk bg-risk-bg px-3 py-2">
          {g.members
            .filter((m) => m.id !== self)
            .map((m, k) => (
              <span key={m.id}>
                {k > 0 && ", "}
                <LinkButton onClick={() => onSelect(`c:${m.id}`)}>
                  {self && k === 0 ? "me " : ""}
                  {m.name}
                </LinkButton>
              </span>
            ))}
          <p className="text-sm text-muted">
            {g.institution.name} · {g.subsector.name} · radhë{" "}
            {g.members.map((m) => m.turns ?? "?").join(" + ")}
          </p>
        </li>
      ))}
    </ul>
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
    return <p className="text-sm text-muted">Asnjë çift me rotacion të mundshëm.</p>;
  return (
    <ul className="space-y-2 text-base">
      {flagged.map((p) => {
        const other = self === p.company_a.id ? p.company_b : self === p.company_b.id ? p.company_a : null;
        return (
          <li key={p.id} className="border-l-4 border-risk bg-risk-bg px-3 py-2">
            {other ? (
              <LinkButton onClick={() => onSelect(`c:${other.id}`)}>me {other.name}</LinkButton>
            ) : (
              <span>
                {p.company_a.name} dhe {p.company_b.name}
              </span>
            )}
            <p className="text-sm text-muted">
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
          <p className="text-sm text-muted">Kompani · NIPT {d.nipt ?? MISSING}</p>
          <h3 className="text-xl font-extrabold tracking-tight">{d.name}</h3>
          <p className="mt-1 flex items-center gap-1.5 text-sm text-muted">
            <CommunityDot id={s?.community} /> {communityLabel(s?.community)}
          </p>
          <Link
            to={`/kompanite/${d.id}`}
            className="link mt-2 inline-block text-base font-semibold"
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
          <p className="text-sm font-semibold text-muted">Rotacion i mundshëm</p>
          {d.rotation_groups ? (
            <GroupList groups={d.rotation_groups} self={d.id} onSelect={onSelect} />
          ) : (
            <PairList pairs={d.rotation} self={d.id} onSelect={onSelect} />
          )}
        </div>
        <div className="space-y-1 border-t border-border pt-3 text-base">
          {!d.owner_data.available ? (
            <p className="text-sm text-muted">
              <span className="font-semibold text-text">Pronar i përbashkët: </span>nuk ka të dhëna.
            </p>
          ) : d.shared_owner_with.length === 0 ? (
            <p className="text-sm text-muted">
              <span className="font-semibold text-text">Pronar i përbashkët: </span>me asnjë kompani
              tjetër.
            </p>
          ) : (
            <>
              <p className="font-semibold">Pronar i përbashkët me:</p>
              <ul className="space-y-1">
                {d.shared_owner_with.map((x) => (
                  <li key={x.id}>
                    <LinkButton onClick={() => onSelect(`c:${x.id}`)}>{x.name}</LinkButton>
                    {x.cobids > 0 && (
                      <span className="ml-2 bg-risk-bg px-1.5 py-0.5 text-sm font-semibold text-risk">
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
        <p className="text-sm text-muted">Institucion{d.city ? ` · ${d.city}` : ""}</p>
        <h3 className="text-xl font-extrabold tracking-tight">{d.name}</h3>
        <p className="mt-1 flex items-center gap-1.5 text-sm text-muted">
          <CommunityDot id={s?.community} /> {communityLabel(s?.community)}
        </p>
        <Link
          to={`/institucionet/${d.id}`}
          className="link mt-2 inline-block text-base font-semibold"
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
            label={<><Term t="HHI" /> (furnitorë efektivë)</>}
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
        <p className="text-sm font-semibold text-muted">Rotacion i mundshëm te ky institucion</p>
        {d.rotation_groups ? (
          <GroupList groups={d.rotation_groups} onSelect={onSelect} />
        ) : (
          <PairList pairs={d.rotation} onSelect={onSelect} />
        )}
      </div>
    </div>
  );
}

/** Possible bid rotation as v3 judges it: graph 1.3's groups taking turns at one buyer. */
function GroupSection({ groups, onSelect }: { groups: RotationGroup[]; onSelect: (id: string) => void }) {
  const wide = useWide();
  return (
    <section>
      <SectionHead
        title={
          <>
            <Term t="rotacion">Rotacion</Term> i mundshëm i ofertave
          </>
        }
        description="Një grup i vogël kompanish fiton me radhë te i njëjti institucion, më rregullisht se rastësia."
      />
      {groups.length === 0 ? (
        <p className="text-base text-muted">Modeli v3 nuk gjeti asnjë grup me rotacion të mundshëm.</p>
      ) : wide ? (
        <div className="overflow-x-auto border-t border-rule">
          <table className="w-full text-left text-base">
            <thead className="text-sm text-muted">
              <tr className="border-b border-border">
                <th className="py-2 pr-3 font-semibold">Kompanitë</th>
                <th className="px-3 py-2 font-semibold">Institucioni · nënsektori</th>
                <th className="px-3 py-2 font-semibold">Radhë</th>
                <th className="px-3 py-2 font-semibold">Ndërrime fituesi</th>
                <th className="px-3 py-2 font-semibold">
                  <Term t="p">p</Term> (e korrigjuar)
                </th>
                <th className="py-2 pl-3 font-semibold">Tenderë</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {groups.map((g) => (
                <tr key={g.id} className="align-top">
                  <td className="py-2.5 pr-3">
                    <div className="flex flex-col">
                      {g.members.map((m) => (
                        <LinkButton key={m.id} onClick={() => onSelect(`c:${m.id}`)}>
                          {m.name}
                        </LinkButton>
                      ))}
                    </div>
                  </td>
                  <td className="px-3 py-2.5">
                    <LinkButton onClick={() => onSelect(`i:${g.institution.id}`)}>{g.institution.name}</LinkButton>
                    <p className="text-sm text-muted">{g.subsector.name}</p>
                  </td>
                  <td className="px-3 py-2.5">{g.members.map((m) => m.turns ?? "?").join(" + ")}</td>
                  <td className="px-3 py-2.5">{formatNumber(g.changes)}</td>
                  <td className="px-3 py-2.5">{g.p_adjusted === null ? MISSING : formatP(g.p_adjusted)}</td>
                  <td className="py-2.5 pl-3">
                    {formatNumber(g.tenders.length)}
                    {g.cover_bids > 0 && (
                      <p className="text-sm text-muted">{formatNumber(g.cover_bids)} oferta mbuluese</p>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <ul className="space-y-3">
          {groups.map((g) => (
            <li key={g.id} className="border-t-2 border-rule pt-3">
              <div className="flex flex-col font-semibold">
                {g.members.map((m) => (
                  <LinkButton key={m.id} onClick={() => onSelect(`c:${m.id}`)}>
                    {m.name}
                  </LinkButton>
                ))}
              </div>
              <p className="mt-1 text-base">
                te <LinkButton onClick={() => onSelect(`i:${g.institution.id}`)}>{g.institution.name}</LinkButton>
              </p>
              <p className="text-sm text-muted">
                {g.subsector.name} · radhë {g.members.map((m) => m.turns ?? "?").join(" + ")} ·{" "}
                {formatNumber(g.tenders.length)} tenderë · p ={" "}
                {g.p_adjusted === null ? MISSING : formatP(g.p_adjusted)}
              </p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function RotationSection({
  rotation,
  onSelect,
}: {
  rotation: Rotation | undefined;
  onSelect: (id: string) => void;
}) {
  const wide = useWide();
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
  const why = (p: RotationPair) =>
    none
      ? failedCriteria(p, rotation).join("; ")
      : p.cover_bids > 0
        ? `${p.cover_bids} oferta mbuluese`
        : "nuk takohen te ky institucion";

  return (
    <section>
      <SectionHead
        title={
          <>
            <Term t="rotacion">Rotacion</Term> i mundshëm i ofertave
          </>
        }
        description={
          rotation
            ? `Dy kompani fitojnë me radhë te i njëjti institucion (secila të paktën ${rotation.min_wins_each} herë) dhe atje nuk konkurrojnë vërtet. Rastësia nuk e shpjegon (p ≤ ${formatNumber(rotation.max_p_chance, 2)}).`
            : undefined
        }
      />
      {flagged.isPending ? (
        <div className="flex justify-center p-6 text-muted">
          <Spinner />
        </div>
      ) : (
        <div className="space-y-4">
          {none && (
            <Alert tone="info" title="Asnjë çift nuk i plotëson të gjitha kriteret">
              Më poshtë janë kandidatët më të fortë dhe arsyeja pse nuk shënohen.
            </Alert>
          )}
          {wide ? (
            <div className="overflow-x-auto border-t border-rule">
              <table className="w-full text-left text-base">
                <thead className="text-sm text-muted">
                  <tr className="border-b border-border">
                    <th className="py-2 pr-3 font-semibold">Kompanitë</th>
                    <th className="px-3 py-2 font-semibold">Institucioni · nënsektori</th>
                    <th className="px-3 py-2 font-semibold">Fitore</th>
                    <th className="px-3 py-2 font-semibold">Radhitje</th>
                    <th className="px-3 py-2 font-semibold">
                      <Term t="p">p</Term> (rastësi)
                    </th>
                    <th className="py-2 pl-3 font-semibold">{none ? "Pse jo" : "Takime"}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {rows.map((p) => (
                    <tr key={p.id} className="align-top">
                      <td className="py-2.5 pr-3">
                        <div className="flex flex-col">
                          <LinkButton onClick={() => onSelect(`c:${p.company_a.id}`)}>{p.company_a.name}</LinkButton>
                          <LinkButton onClick={() => onSelect(`c:${p.company_b.id}`)}>{p.company_b.name}</LinkButton>
                        </div>
                      </td>
                      <td className="px-3 py-2.5">
                        <LinkButton onClick={() => onSelect(`i:${p.institution.id}`)}>{p.institution.name}</LinkButton>
                        <p className="text-sm text-muted">{p.subsector.name}</p>
                      </td>
                      <td className="px-3 py-2.5">
                        {p.wins_a} + {p.wins_b}
                        <p className="text-sm text-muted">nga {p.cell_tenders}</p>
                      </td>
                      <td className="px-3 py-2.5">{formatPercent(p.alternation)}</td>
                      <td className="px-3 py-2.5">{formatP(p.p_chance)}</td>
                      <td className="py-2.5 pl-3 text-sm">{why(p)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <ul className="space-y-3">
              {rows.map((p) => (
                <li key={p.id} className="border-t-2 border-rule pt-3">
                  <div className="flex flex-col font-semibold">
                    <LinkButton onClick={() => onSelect(`c:${p.company_a.id}`)}>{p.company_a.name}</LinkButton>
                    <LinkButton onClick={() => onSelect(`c:${p.company_b.id}`)}>{p.company_b.name}</LinkButton>
                  </div>
                  <p className="mt-1 text-base">
                    te <LinkButton onClick={() => onSelect(`i:${p.institution.id}`)}>{p.institution.name}</LinkButton>
                  </p>
                  <p className="text-sm text-muted">
                    {p.subsector.name} · {p.wins_a} + {p.wins_b} fitore nga {p.cell_tenders} · radhitje{" "}
                    {formatPercent(p.alternation)} · p = {formatP(p.p_chance)}
                  </p>
                  <p className="mt-1 text-sm">{why(p)}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}

function ConcentrationSection({ onSelect }: { onSelect: (id: string) => void }) {
  const wide = useWide();
  const rows = useQuery({
    queryKey: ["network", "concentration"],
    queryFn: () => api<ConcentrationRow[]>("/api/network/concentration?limit=10"),
  });
  return (
    <section>
      <SectionHead
        title="Përqendrimi i shpenzimeve"
        description={
          <>
            Institucionet që shpenzojnë më shumë te pak furnitorë, sipas <Term t="HHI" /> (1 = një
            furnitor i vetëm).
          </>
        }
      />
      {rows.isPending ? (
        <div className="flex justify-center p-6 text-muted">
          <Spinner />
        </div>
      ) : wide ? (
        <div className="overflow-x-auto border-t border-rule">
          <table className="w-full text-left text-base">
            <thead className="text-sm text-muted">
              <tr className="border-b border-border">
                <th className="py-2 pr-3 font-semibold">Institucioni</th>
                <th className="px-3 py-2 text-right font-semibold">Tenderë</th>
                <th className="px-3 py-2 text-right font-semibold">Furnitorë</th>
                <th className="px-3 py-2 font-semibold">Furnitori kryesor</th>
                <th className="px-3 py-2 text-right font-semibold">Top 3</th>
                <th className="py-2 pl-3 text-right font-semibold">
                  <Term t="HHI" />
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {(rows.data ?? []).map((r) => (
                <tr key={r.institution.id} className="align-top">
                  <td className="py-2.5 pr-3">
                    <span className="flex items-center gap-2">
                      <CommunityDot id={r.community} />
                      <LinkButton onClick={() => onSelect(`i:${r.institution.id}`)}>{r.institution.name}</LinkButton>
                    </span>
                  </td>
                  <td className="px-3 py-2.5 text-right">{formatNumber(r.n_tenders)}</td>
                  <td className="px-3 py-2.5 text-right">{formatNumber(r.n_suppliers)}</td>
                  <td className="px-3 py-2.5">
                    {r.top1.id !== null ? (
                      <LinkButton onClick={() => onSelect(`c:${r.top1.id}`)}>{r.top1.name}</LinkButton>
                    ) : (
                      MISSING
                    )}
                    <p className="text-sm text-muted">{formatPercent(r.top1.share)}</p>
                  </td>
                  <td className="px-3 py-2.5 text-right">{formatPercent(r.topk_share)}</td>
                  <td className="py-2.5 pl-3 text-right font-semibold">{formatNumber(r.hhi, 2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <ul className="space-y-3">
          {(rows.data ?? []).map((r) => (
            <li key={r.institution.id} className="border-t-2 border-rule pt-3">
              <p className="flex items-center gap-2 font-semibold">
                <CommunityDot id={r.community} />
                <LinkButton onClick={() => onSelect(`i:${r.institution.id}`)}>{r.institution.name}</LinkButton>
              </p>
              <p className="text-sm text-muted">
                HHI {formatNumber(r.hhi, 2)} · {formatNumber(r.n_tenders)} tenderë ·{" "}
                {formatNumber(r.n_suppliers)} furnitorë · top 3: {formatPercent(r.topk_share)}
              </p>
              {r.top1.id !== null && (
                <p className="text-sm">
                  Kryesori: <LinkButton onClick={() => onSelect(`c:${r.top1.id}`)}>{r.top1.name}</LinkButton>{" "}
                  ({formatPercent(r.top1.share)})
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/** Real full screen where the browser allows it; otherwise the panel covers the window. */
function useFullscreen() {
  const ref = useRef<HTMLElement>(null);
  const [on, setOn] = useState(false);
  useEffect(() => {
    const sync = () => {
      if (!document.fullscreenElement) setOn(false);
    };
    const esc = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOn(false);
    };
    document.addEventListener("fullscreenchange", sync);
    window.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("fullscreenchange", sync);
      window.removeEventListener("keydown", esc);
    };
  }, []);
  const toggle = useCallback(() => {
    if (!on) {
      ref.current?.requestFullscreen?.().catch(() => {});
      setOn(true);
    } else {
      if (document.fullscreenElement) document.exitFullscreen?.().catch(() => {});
      setOn(false);
    }
  }, [on]);
  return { ref, on, toggle };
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
  // Possible rotation follows the app's model: v3's groups (graph 1.3), else v2's pairs.
  const groups = useQuery({
    queryKey: ["network", "rotation-groups"],
    queryFn: () => api<RotationGroupList>("/api/network/rotation-groups"),
  });
  const v3 = groups.data?.model === "v3" ? groups.data.groups : null;
  // With v3, the red rings mark members of a v3 group (and the buyers where a group was found).
  const shown = useMemo(() => {
    if (!graph.data || !v3) return graph.data;
    const count = new Map<string, number>();
    for (const g of v3) {
      for (const m of g.members) count.set(`c:${m.id}`, (count.get(`c:${m.id}`) ?? 0) + 1);
      count.set(`i:${g.institution.id}`, (count.get(`i:${g.institution.id}`) ?? 0) + 1);
    }
    return {
      ...graph.data,
      nodes: graph.data.nodes.map((n) => ({ ...n, rotation_pairs: count.get(n.id) ?? 0 })),
    };
  }, [graph.data, v3]);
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
  const [minWins, setMinWins] = useState(2);
  const { ref: fullRef, on: fullOn, toggle: toggleFull } = useFullscreen();

  const nodesById = useMemo(
    () => new Map((graph.data?.nodes ?? []).map((n) => [n.id, n])),
    [graph.data],
  );
  const matches = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (q.length < 2) return [];
    return (graph.data?.nodes ?? []).filter((n) => n.name.toLowerCase().includes(q)).slice(0, 6);
  }, [graph.data, query]);
  const weak = useMemo(() => (graph.data?.edges ?? []).filter((e) => e.wins < 2).length, [graph.data]);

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
    <div className="space-y-12">
      <PageHeader title="Rrjeti" kicker="Kush fiton te kush">
        Çdo vijë lidh një institucion me një kompani që ka fituar te ai. Ngjyrat janë grupe që punojnë
        kryesisht me njëri-tjetrin (metoda <Term t="Louvain" />
        ).
      </PageHeader>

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

          <section
            aria-label="Përmbledhje e rrjetit"
            className="grid grid-cols-2 gap-6 sm:grid-cols-3 lg:grid-cols-5"
          >
            <StatTile label="Grupe" value={formatNumber(s.stats.communities)} />
            <StatTile
              label={<Term t="modulariteti">Modulariteti</Term>}
              value={formatNumber(s.stats.modularity, 2)}
            />
            <StatTile label="Lidhje institucion–kompani" value={formatNumber(s.stats.edges)} />
            {v3 ? (
              <StatTile label="Grupe me rotacion të mundshëm" value={formatNumber(v3.length)} />
            ) : (
              <StatTile label="Çifte me rotacion të mundshëm" value={formatNumber(s.stats.flagged_pairs)} />
            )}
            <StatTile
              label="Kompani me pronar të përbashkët"
              value={`${formatNumber(s.stats.shared_owner_pairs ?? 0)} çifte`}
              hint={`${formatNumber(s.stats.shared_owner_cobid_tenders ?? 0)} tenderë ku ofertojnë kundër njëra-tjetrës`}
            />
          </section>

          <section
            ref={fullRef}
            aria-label="Grafi i rrjetit"
            className={cx(fullOn && "fixed inset-0 z-[70] flex flex-col overflow-auto bg-bg p-3 sm:p-4")}
          >
            <div className="rule-top space-y-3 pt-3">
              <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Grupet">
                <button
                  type="button"
                  onClick={() => setCommunity(null)}
                  aria-pressed={community === null}
                  className={cx(
                    "border px-3 py-1.5 text-sm font-semibold",
                    community === null ? "border-rule bg-text text-bg" : "border-border hover:border-rule",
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
                      "flex items-center gap-1.5 border px-3 py-1.5 text-sm",
                      community === c.id
                        ? "border-rule bg-surface-2 font-semibold"
                        : "border-border hover:border-rule",
                    )}
                  >
                    <CommunityDot id={c.id} />
                    {communityLabel(c.id)}
                    <span className="text-muted">({c.size})</span>
                  </button>
                ))}
                <div className="relative w-full sm:ml-auto sm:w-72">
                  <Search
                    className="pointer-events-none absolute top-3 left-3 size-4 text-muted"
                    aria-hidden="true"
                  />
                  <input
                    type="search"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Kërko institucion ose kompani"
                    aria-label="Kërko institucion ose kompani"
                    className="h-10 w-full border border-border bg-surface pr-3 pl-9 text-base focus:border-rule focus:outline-none"
                  />
                  {matches.length > 0 && (
                    <ul className="absolute right-0 z-30 mt-1 w-full border border-rule bg-surface shadow-lg">
                      {matches.map((n) => (
                        <li key={n.id}>
                          <button
                            type="button"
                            onClick={() => {
                              select(n.id);
                              setQuery("");
                            }}
                            className="flex w-full items-center gap-2 px-3 py-2 text-left text-base hover:bg-surface-2"
                          >
                            <CommunityDot id={n.community} />
                            {n.name}
                            <span className="ml-auto text-sm text-muted">
                              {n.kind === "institution" ? "institucion" : "kompani"}
                            </span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
              <NetworkLegend
                minWins={minWins}
                hiddenEdges={weak}
                onToggleWeak={() => setMinWins(minWins > 1 ? 1 : 2)}
              />
            </div>

            <div
              className={cx(
                "mt-4 grid gap-4 lg:grid-cols-[minmax(0,1fr)_24rem] 3xl:grid-cols-[minmax(0,1fr)_28rem] 4xl:grid-cols-[minmax(0,1fr)_32rem]",
                fullOn && "min-h-0 flex-1",
              )}
            >
              <div className={cx("min-w-0 border border-border", fullOn && "min-h-[60vh]")}>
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
                    graph={shown ?? graph.data}
                    rotationUnit={v3 ? "group" : "pair"}
                    selectedId={selected}
                    community={community}
                    onSelect={select}
                    minWins={minWins}
                    fullscreen={fullOn}
                    onToggleFullscreen={toggleFull}
                  />
                )}
              </div>

              <aside
                aria-label="Detajet"
                className={cx(
                  "h-fit border border-border bg-surface lg:sticky lg:top-20",
                  fullOn && "lg:max-h-full lg:overflow-auto",
                )}
              >
                <div className="flex items-center justify-between border-b border-border px-5 py-3">
                  <h2 className="text-lg font-bold">Detajet</h2>
                  {selected && (
                    <button
                      type="button"
                      onClick={() => setSelected(null)}
                      aria-label="Hiq zgjedhjen"
                      className="p-1 text-muted hover:bg-surface-2 hover:text-text"
                    >
                      <X className="size-5" />
                    </button>
                  )}
                </div>
                <Details selectedId={selected} onSelect={select} />
              </aside>
            </div>
            <p className="mt-3 text-sm text-muted">
              Rrota e miut ose dy gishta për zmadhim, tërhiqni për ta lëvizur. Kalimi mbi një nyje ndez
              lidhjet e saj.
            </p>
          </section>

          {groups.isPending ? null : v3 ? (
            <GroupSection groups={v3} onSelect={select} />
          ) : (
            <RotationSection rotation={s.config?.rotation} onSelect={select} />
          )}
          <ConcentrationSection onSelect={select} />

          <p className="text-sm text-muted">
            {DISCLAIMER} Versioni i rrjetit: <code>{s.model_version}</code>.
          </p>
        </>
      )}
    </div>
  );
}
