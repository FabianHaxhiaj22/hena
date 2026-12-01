import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, Check, Network } from "lucide-react";
import { Link, useParams } from "react-router";
import { Dl, EntityLink } from "../components/Bits";
import { ExplainPanel } from "../components/ExplainPanel";
import { RiskLevel } from "../components/RiskLevel";
import { Alert } from "../components/ui/Alert";
import { Card, CardHeader } from "../components/ui/Card";
import { cx } from "../components/ui/cx";
import { PageLoader } from "../components/ui/Spinner";
import { MODE_LABELS, type DocumentAnalysis, type TenderDocument } from "../lib/ai";
import { api } from "../lib/api";
import { formatDate, formatDateTime, formatLek, formatNumber, formatPercent, MISSING } from "../lib/format";
import {
  FLAG_GROUP_LABELS,
  LEVEL_BY_CODE,
  NETWORK_LINK,
  type FlagRow,
  type Reason,
  type TenderDetail,
} from "../lib/platform";

function Reasons({ reasons, total }: { reasons: Reason[]; total: number }) {
  const max = Math.max(...reasons.map((r) => r.contribution), 0.0001);
  return (
    <ul className="space-y-3">
      {reasons.map((r) => (
        <li key={`${r.kind}-${r.code}`} className="text-sm">
          <div className="flex items-baseline justify-between gap-3">
            <span>
              {r.label}
              {r.display && <span className="text-muted"> · {r.display}</span>}
            </span>
            <span className="shrink-0 text-xs text-muted tabular-nums">
              {total > 0 ? formatPercent(r.contribution / total) : MISSING}
            </span>
          </div>
          <div className="mt-1 h-2 rounded-r-full bg-surface-2">
            <div
              className={cx(
                "h-2 rounded-r-full",
                r.kind === "flag" ? "bg-primary/80" : "bg-derived/60",
              )}
              style={{ width: `${(r.contribution / max) * 100}%` }}
            />
          </div>
          <p className="mt-0.5 text-[11px] text-muted">
            {r.kind === "flag" ? "Tregues (rregull)" : "Isolation Forest (SHAP)"}
          </p>
        </li>
      ))}
    </ul>
  );
}

function FlagList({ flags }: { flags: FlagRow[] }) {
  const fired = flags.filter((f) => f.triggered);
  const quiet = flags.filter((f) => !f.triggered);
  return (
    <div className="space-y-4">
      {fired.length === 0 ? (
        <p className="text-sm text-muted">Asnjë tregues nuk u ndez për këtë tender.</p>
      ) : (
        <ul className="space-y-2">
          {fired.map((f) => (
            <li key={f.code} className="rounded-lg border border-border px-4 py-3">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <p className="flex items-center gap-2 font-medium">
                  <AlertTriangle className="size-4 shrink-0 text-warning" aria-hidden="true" />
                  {f.label}
                </p>
                <span className="text-xs text-muted">
                  {FLAG_GROUP_LABELS[f.group]}
                  {f.strength < 1 ? ` · forca ${formatNumber(f.strength, 2)}` : ""}
                  {f.weight !== null ? ` · pesha ${formatNumber(f.weight, 2)}` : ""}
                </span>
              </div>
              {f.evidence && <p className="mt-1 text-sm text-text/90">{f.evidence}</p>}
            </li>
          ))}
        </ul>
      )}
      {quiet.length > 0 && (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted hover:text-text">
            Treguesit që nuk u ndezën ({quiet.length})
          </summary>
          <ul className="mt-2 grid gap-1 sm:grid-cols-2">
            {quiet.map((f) => (
              <li key={f.code} className="flex items-center gap-2 text-muted">
                <Check className="size-3.5 shrink-0 text-success" aria-hidden="true" />
                {f.label}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function NetworkCard({ d }: { d: TenderDetail }) {
  const n = d.network;
  const t = d.tender;
  return (
    <Card>
      <CardHeader
        title="Sinjalet e rrjetit"
        description="Nga grafi i kompanive: rotacioni, pronarët e përbashkët dhe përqendrimi."
        action={
          <div className="flex flex-wrap gap-2 text-sm">
            {t.institution && (
              <Link
                to={NETWORK_LINK.institution(t.institution.id)}
                className="inline-flex items-center gap-1.5 text-primary underline-offset-2 hover:underline"
              >
                <Network className="size-4" aria-hidden="true" />
                Institucioni në rrjet
              </Link>
            )}
            {t.winner && (
              <Link
                to={NETWORK_LINK.company(t.winner.id)}
                className="inline-flex items-center gap-1.5 text-primary underline-offset-2 hover:underline"
              >
                <Network className="size-4" aria-hidden="true" />
                Fituesi në rrjet
              </Link>
            )}
          </div>
        }
      />
      {!n ? (
        <p className="px-5 py-4 text-sm text-muted">Rrjeti nuk është llogaritur ende.</p>
      ) : (
        <div className="grid gap-4 px-5 py-4 md:grid-cols-3">
          <div className="space-y-1">
            <p className="text-xs font-medium text-muted">Rotacioni i ofertave</p>
            {n.rotation.flag ? (
              <div className="rounded-lg bg-warning-bg px-3 py-2 text-sm text-warning">
                <p className="font-medium">Rotacion i mundshëm</p>
                <p className="text-text/90">
                  me{" "}
                  {n.rotation.partner ? (
                    <EntityLink to={`/kompanite/${n.rotation.partner.id}`}>
                      {n.rotation.partner.name}
                    </EntityLink>
                  ) : (
                    "një kompani tjetër"
                  )}
                  {n.rotation.pair &&
                    ` · ${n.rotation.pair.wins_a} + ${n.rotation.pair.wins_b} fitore, radhitje ${formatPercent(n.rotation.pair.alternation)}, p = ${formatNumber(n.rotation.pair.p_chance, 3)}`}
                </p>
              </div>
            ) : (
              <p className="text-sm">Asnjë rotacion i gjetur.</p>
            )}
          </div>
          <div className="space-y-1">
            <p className="text-xs font-medium text-muted">Pronarë të përbashkët</p>
            {n.shared_owner.flag ? (
              <ul className="space-y-1 rounded-lg bg-warning-bg px-3 py-2 text-sm">
                {n.shared_owner.pairs.map(([a, b]) => (
                  <li key={`${a.id}-${b.id}`}>
                    <EntityLink to={`/kompanite/${a.id}`}>{a.name}</EntityLink> dhe{" "}
                    <EntityLink to={`/kompanite/${b.id}`}>{b.name}</EntityLink> ofertuan të dyja
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm">Asnjë çift ofertuesish me pronar të përbashkët.</p>
            )}
          </div>
          <div className="space-y-1">
            <p className="text-xs font-medium text-muted">Përqendrimi i blerësit</p>
            <Dl
              items={[
                ["HHI i institucionit", formatNumber(n.concentration.buyer_hhi, 2)],
                [
                  `Pesha e ${n.concentration.top_k ?? 3} furnitorëve kryesorë`,
                  formatPercent(n.concentration.buyer_topk_share),
                ],
                ["Pesha e fituesit te institucioni", formatPercent(n.concentration.winner_share_value, 1)],
                ["Furnitorë efektivë", formatNumber(n.concentration.effective_suppliers, 1)],
              ]}
            />
          </div>
        </div>
      )}
    </Card>
  );
}

function AnalysisColumn({ a, unitPriceNote }: { a: DocumentAnalysis | undefined; unitPriceNote: string }) {
  if (!a) return <p className="text-sm text-muted">Pa analizë në këtë mënyrë.</p>;
  return (
    <div className="space-y-3 text-sm">
      <p className="text-xs text-muted">
        {MODE_LABELS[a.mode]}
        {a.llm_model ? ` · ${a.llm_model}` : ""}
      </p>
      {a.fallback_reason && (
        <p className="text-xs text-warning">U përdorën rregullat: {a.fallback_reason}</p>
      )}
      <Dl
        items={[
          ["Artikulli", a.item],
          ["Sasia", a.quantity !== null ? `${formatNumber(a.quantity)} ${a.unit ?? ""}` : "nuk u gjet"],
          ["Çmimi për njësi", a.unit_price !== null ? formatLek(a.unit_price) : MISSING],
        ]}
      />
      {a.quantity_evidence && (
        <blockquote className="border-l-2 border-border pl-3 text-xs text-muted">
          «{a.quantity_evidence}»
        </blockquote>
      )}
      <p className="text-xs text-muted">{unitPriceNote}</p>
      <div>
        <p className="text-xs font-medium text-muted">
          Kërkesa të përshtatura për një markë ({a.tailored_requirements.length})
        </p>
        {a.tailored_requirements.length === 0 ? (
          <p className="text-sm">Asnjë.</p>
        ) : (
          <ul className="mt-1 space-y-2">
            {a.tailored_requirements.map((r, i) => (
              <li key={i} className="rounded-lg bg-warning-bg px-3 py-2">
                <p className="text-sm">«{r.text}»</p>
                <p className="text-xs text-muted">
                  {r.brand ? `Marka: ${r.brand} · ` : ""}
                  {r.reason}
                </p>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function DocumentCard({ id }: { id: number }) {
  const doc = useQuery({
    queryKey: ["tender-document", id],
    queryFn: () => api<TenderDocument>(`/api/tenders/${id}/document`),
    retry: false,
  });
  return (
    <Card>
      <CardHeader
        title="Analiza e dokumentit të kritereve"
        description="Sasia, çmimi për njësi dhe kërkesat e përshtatura: rregullat dhe modeli gjuhësor krah për krah."
      />
      <div className="space-y-4 px-5 py-4">
        {doc.isPending && <p className="text-sm text-muted">Duke u ngarkuar…</p>}
        {doc.isError && <Alert tone="danger">{doc.error.message}</Alert>}
        {doc.data && (
          <>
            <div className="grid gap-6 md:grid-cols-2">
              {(["llm", "rules"] as const).map((m) => (
                <div key={m} className="space-y-2">
                  <h3 className="font-medium">{m === "llm" ? "Modeli gjuhësor (Gemini)" : "Rregullat"}</h3>
                  <AnalysisColumn
                    a={doc.data.analyses.find((a) => a.mode === m)}
                    unitPriceNote="Çmimi për njësi = oferta fituese / sasia."
                  />
                </div>
              ))}
            </div>
            <details className="text-sm">
              <summary className="cursor-pointer text-muted hover:text-text">
                Teksti i dokumentit ({doc.data.document.key})
              </summary>
              <pre className="mt-2 max-h-96 overflow-auto rounded-lg bg-surface-2 p-3 text-xs whitespace-pre-wrap">
                {doc.data.document.text}
              </pre>
              <p className="mt-1 text-xs text-muted">{doc.data.note}</p>
            </details>
          </>
        )}
      </div>
    </Card>
  );
}

export function TenderDetailPage() {
  const { id } = useParams();
  const q = useQuery({
    queryKey: ["tender", id],
    queryFn: () => api<TenderDetail>(`/api/tenders/${id}`),
  });
  if (q.isPending) return <PageLoader />;
  if (q.isError)
    return (
      <Alert tone="danger" title="Tenderi nuk u ngarkua">
        {q.error.message}
      </Alert>
    );
  const d = q.data;
  const t = d.tender;
  const r = d.risk;
  const reasonTotal = r ? r.reasons.reduce((s, x) => s + x.contribution, 0) : 0;
  const sub = d.subsector;

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <Link to="/tenderet" className="inline-flex items-center gap-1 text-sm text-muted hover:text-text">
          <ArrowLeft className="size-4" aria-hidden="true" />
          Tenderët
        </Link>
        <p className="text-sm text-muted">
          {t.key} · {t.reference}
        </p>
        <h1 className="text-2xl font-semibold tracking-tight">{t.title}</h1>
        <p className="text-sm">
          {t.institution && (
            <EntityLink to={`/institucionet/${t.institution.id}`}>{t.institution.name}</EntityLink>
          )}
          {t.winner && (
            <>
              <span className="text-muted"> → fitues: </span>
              <EntityLink to={`/kompanite/${t.winner.id}`}>{t.winner.name}</EntityLink>
            </>
          )}
        </p>
      </header>

      <div className="grid gap-6 lg:grid-cols-[1fr_1.2fr]">
        <Card>
          <CardHeader title="Rreziku" description={d.disclaimer} />
          <div className="space-y-4 px-5 py-4">
            {r ? (
              <>
                <RiskLevel level={r.level} score={r.score} size="lg" />
                <p className="text-sm text-muted">
                  {r.level === "larte"
                    ? "Ndër 10% më të rrezikshmit"
                    : r.level === "mesem"
                      ? "Ndër 30% më të rrezikshmit"
                      : "Jo ndër 30% më të rrezikshmit"}{" "}
                  të nënsektorit {sub.rules?.name ?? ""}. Rezultati {formatNumber(r.score, 0)} do të
                  thotë: më i rrezikshëm se {formatNumber(r.score, 0)}% e tenderëve të këtij
                  nënsektori.
                </p>
                <Dl
                  items={[
                    ["Pjesa nga treguesit (90%)", formatNumber(r.rule_component, 2)],
                    ["Pjesa nga Isolation Forest (10%)", formatNumber(r.anomaly_component, 2)],
                    ["Modeli", <span className="font-mono text-xs">{r.model_version}</span>],
                    ["Niveli", `Rrezik ${LEVEL_BY_CODE[r.level].label}`],
                  ]}
                />
              </>
            ) : (
              <p className="text-sm text-muted">Modeli i rrezikut nuk është llogaritur ende.</p>
            )}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Pse? Arsyet kryesore"
            description="Sa i shton secila arsye rezultatit (SHAP për Isolation Forest, ndarja e saktë për treguesit)."
          />
          <div className="px-5 py-4">
            {r && r.reasons.length > 0 ? (
              <Reasons reasons={r.reasons} total={reasonTotal} />
            ) : (
              <p className="text-sm text-muted">Pa arsye të ruajtura.</p>
            )}
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader
          title="Treguesit e rrezikut"
          description="Njëmbëdhjetë treguesit e modelit v2. Për secilin që u ndez: provat nga të dhënat."
        />
        <div className="px-5 py-4">
          <FlagList flags={d.flags} />
        </div>
      </Card>

      <ExplainPanel tenderId={t.id} />

      <NetworkCard d={d} />

      {d.document.available ? (
        <DocumentCard id={t.id} />
      ) : (
        <Card className="px-5 py-4 text-sm text-muted">
          Ky tender nuk ka dokument kriteresh (dokumente sintetike ka vetëm për 300 tenderë
          furnizimi).
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Të dhënat e tenderit" />
          <div className="px-5 py-4">
            <Dl
              items={[
                ["Procedura", t.procedure],
                ["Lloji i kontratës", t.contract_type],
                ["Shpallur më", formatDate(t.announced_on)],
                ["Afati i ofertave", formatDateTime(t.submission_deadline)],
                ["Fituesi u shpall më", formatDate(t.awarded_on)],
                ["Statusi", t.status],
                ["Fondi limit", formatLek(t.ceiling)],
                [
                  "Oferta fituese",
                  `${formatLek(t.value)}${t.bid_ratio !== null ? ` (${formatPercent(t.bid_ratio, 1)} e fondit)` : ""}`,
                ],
                ["Ofertues", formatNumber(t.num_bidders)],
              ]}
            />
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Nënsektori"
            description="Rregullat me fjalë kyçe (që përdor modeli i rrezikut) dhe mendimi i dytë i klasifikuesit."
          />
          <div className="space-y-3 px-5 py-4">
            <Dl
              items={[
                ["Rregullat (fjalë kyçe)", sub.rules?.name],
                [
                  "Klasifikuesi (TF-IDF + regresion logjistik)",
                  sub.classifier
                    ? `${sub.classifier.name} (${formatPercent(sub.classifier.confidence)} siguri)`
                    : "pa etiketë",
                ],
              ]}
            />
            {sub.agree === false && (
              <Alert tone="warning">
                Klasifikuesi nuk pajtohet me rregullat. Rezultati i rrezikut përdor rregullat; në
                testin me shabllone të paparë rregullat kishin saktësi më të lartë (67% kundrejt
                51%).
              </Alert>
            )}
            {sub.agree === true && <p className="text-sm text-muted">Të dyja metodat pajtohen.</p>}
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader title={`Ofertat (${d.bids.length})`} />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-border text-xs text-muted">
              <tr>
                <th className="px-5 py-2 font-medium">Renditja</th>
                <th className="px-5 py-2 font-medium">Kompania</th>
                <th className="px-5 py-2 font-medium">NIPT</th>
                <th className="px-5 py-2 text-right font-medium">Oferta</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {d.bids.map((b) => (
                <tr key={b.company.id}>
                  <td className="px-5 py-2 tabular-nums">{b.rank ?? MISSING}</td>
                  <td className="px-5 py-2">
                    <EntityLink to={`/kompanite/${b.company.id}`}>{b.company.name}</EntityLink>
                    {b.is_winner && (
                      <span className="ml-2 rounded-full bg-success-bg px-2 py-0.5 text-xs text-success">
                        fitues
                      </span>
                    )}
                    {b.is_disqualified && (
                      <span className="ml-2 rounded-full bg-surface-2 px-2 py-0.5 text-xs text-muted">
                        skualifikuar
                      </span>
                    )}
                  </td>
                  <td className="px-5 py-2 font-mono text-xs">{b.company.nipt}</td>
                  <td className="px-5 py-2 text-right tabular-nums">{formatLek(b.value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {d.appeals.length > 0 && (
        <Card>
          <CardHeader title={`Ankesat në KPP (${d.appeals.length})`} />
          <ul className="divide-y divide-border text-sm">
            {d.appeals.map((a, i) => (
              <li key={i} className="flex flex-wrap justify-between gap-2 px-5 py-3">
                <span>
                  {a.complaint_number ?? "Ankesë"} · {formatDate(a.filed_on)}
                  {a.complainant && (
                    <>
                      {" "}
                      · ankues:{" "}
                      <EntityLink to={`/kompanite/${a.complainant.id}`}>{a.complainant.name}</EntityLink>
                    </>
                  )}
                </span>
                <span
                  className={cx(
                    "rounded-full px-2 py-0.5 text-xs",
                    a.upheld ? "bg-warning-bg text-warning" : "bg-surface-2 text-muted",
                  )}
                >
                  {a.upheld === true ? "e pranuar" : a.upheld === false ? "e refuzuar" : "pa vendim të qartë"}
                  {a.decision_type ? ` (${a.decision_type})` : ""}
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}
