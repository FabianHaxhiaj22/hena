import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Check, Network } from "lucide-react";
import type { CSSProperties, ReactNode } from "react";
import { Link, useParams } from "react-router";
import { EntityLink } from "../components/Bits";
import { DossierButton } from "../components/DossierButton";
import { ExplainPanel } from "../components/ExplainPanel";
import { LabelPanel } from "../components/LabelPanel";
import { LevelMeter, RiskLevel } from "../components/RiskLevel";
import { Term } from "../components/Term";
import { Alert } from "../components/ui/Alert";
import { SectionHead } from "../components/ui/Card";
import { cx } from "../components/ui/cx";
import { PageLoader, SkeletonLines } from "../components/ui/Spinner";
import { MODE_LABELS, type DocumentAnalysis, type TenderDocument } from "../lib/ai";
import { api } from "../lib/api";
import { useMe } from "../lib/auth";
import { canLabel } from "../lib/feedback";
import { formatDate, formatDateTime, formatLek, formatNumber, formatPercent, MISSING } from "../lib/format";
import {
  FLAG_GROUP_LABELS,
  NETWORK_LINK,
  searchLink,
  type FlagRow,
  type Reason,
  type TenderDetail,
} from "../lib/platform";

/** A fact in the lede that is also a fired indicator: underlined in the risk colour. */
function Mark({ on, children }: { on: boolean; children: ReactNode }) {
  return on ? (
    <mark className="bg-transparent text-inherit shadow-[inset_0_-0.4em_0_var(--c-risk-bg)]">{children}</mark>
  ) : (
    <>{children}</>
  );
}

/** One plain sentence: who bought from whom, for how much, with how much competition. */
function Lede({ d }: { d: TenderDetail }) {
  const t = d.tender;
  const fired = new Set(d.flags.filter((f) => f.triggered).map((f) => f.code));
  const days =
    d.flags.find((f) => f.code === "short_deadline")?.observed ??
    (t.announced_on && t.submission_deadline
      ? Math.round((Date.parse(t.submission_deadline) - Date.parse(t.announced_on)) / 86_400_000)
      : null);
  if (!t.institution || !t.winner) return null;
  return (
    <p className="max-w-measure font-serif text-xl leading-relaxed sm:text-[1.4rem]">
      {t.institution.name} bleu nga {t.winner.name}
      {t.num_bidders === 1 ? (
        <>
          , <Mark on={fired.has("single_bidder")}>e vetmja ofertuese</Mark>,
        </>
      ) : t.num_bidders ? (
        ` (${t.num_bidders} ofertues)`
      ) : (
        ""
      )}{" "}
      për {formatLek(t.value)}
      {t.bid_ratio !== null && (
        <>
          , <Mark on={fired.has("high_bid_ratio")}>{formatPercent(t.bid_ratio, 1)} e fondit limit</Mark>
        </>
      )}
      {days !== null && days !== undefined && (
        <>
          , me <Mark on={fired.has("short_deadline")}>{formatNumber(days, 0)} ditë afat</Mark> për oferta
        </>
      )}
      .
    </p>
  );
}

function Verdict({ d, labelling }: { d: TenderDetail; labelling: boolean }) {
  const r = d.risk;
  if (!r)
    return (
      <div className="border-t-[6px] border-rule bg-surface p-6">
        <p className="text-base text-muted">Modeli i rrezikut nuk është llogaritur ende.</p>
      </div>
    );
  const share =
    r.level === "larte"
      ? "Ndër 10% më të rrezikshmit"
      : r.level === "mesem"
        ? "Ndër 30% më të rrezikshmit"
        : "Jo ndër 30% më të rrezikshmit";
  return (
    <div
      className={cx(
        "border-t-[6px] bg-surface p-6",
        r.level === "larte" ? "border-risk" : r.level === "mesem" ? "border-risk-mid" : "border-chart-soft",
      )}
    >
      <p className="text-sm font-bold tracking-[0.08em] text-muted uppercase">Verdikti</p>
      <div className="mt-2">
        <RiskLevel level={r.level} score={r.score} size="lg" />
      </div>
      <p className="mt-3 text-base">
        {d.model === "v3" ? (
          // v3 ranks half among all tenders and half within the subsector, as one list.
          <>
            {share} të të gjithë tenderëve, krahasuar edhe brenda{" "}
            <Term t="nënsektori">nënsektorit</Term> «{d.subsector.rules?.name ?? MISSING}».
          </>
        ) : (
          <>
            {share} të <Term t="nënsektori">nënsektorit</Term> «{d.subsector.rules?.name ?? MISSING}».
          </>
        )}
      </p>
      <p className="mt-1 text-sm text-muted">
        <Term t="rezultati">Rezultati</Term> {formatNumber(r.score, 0)} nga 100 · {d.disclaimer}
      </p>
      {labelling && (
        <a href="#vleresimi" className="link mt-3 inline-block text-sm font-semibold">
          A ju duket e dyshimtë? Vlerësojeni ↓
        </a>
      )}
    </div>
  );
}

function Reasons({ reasons }: { reasons: Reason[] }) {
  const total = reasons.reduce((s, x) => s + x.contribution, 0);
  const max = Math.max(...reasons.map((r) => r.contribution), 0.0001);
  return (
    <ul className="divide-y divide-border border-y border-border">
      {reasons.map((r, k) => (
        <li
          key={`${r.kind}-${r.code}`}
          className="grid grid-cols-[minmax(0,1fr)_3.5rem] gap-x-6 gap-y-1.5 py-3 sm:grid-cols-[minmax(0,1fr)_16rem_3.5rem] sm:items-center"
        >
          <span className="text-base">
            {r.label}
            {r.display && <span className="text-muted"> · {r.display}</span>}
            <span className="ml-2 text-sm text-muted">
              {r.kind === "flag" ? (
                "tregues"
              ) : (
                <>
                  modeli (<Term t="SHAP" />)
                </>
              )}
            </span>
          </span>
          <span className="order-3 col-span-2 h-3 bg-track sm:order-none sm:col-span-1">
            <span
              data-reveal="x"
              className={cx("seq block h-3", r.kind === "flag" ? "bg-risk" : "bg-chart-soft")}
              style={{ width: `${(r.contribution / max) * 100}%`, "--i": k } as CSSProperties}
            />
          </span>
          <span className="text-right font-bold">{total > 0 ? formatPercent(r.contribution / total) : MISSING}</span>
        </li>
      ))}
    </ul>
  );
}

function Evidence({ flags }: { flags: FlagRow[] }) {
  const fired = flags.filter((f) => f.triggered);
  const quiet = flags.filter((f) => !f.triggered);
  return (
    <div className="space-y-4">
      {fired.length === 0 ? (
        <p className="text-base text-muted">Asnjë tregues nuk u ndez për këtë tender.</p>
      ) : (
        <ol className="divide-y divide-border border-y border-border">
          {fired.map((f, i) => (
            <li key={f.code} className="grid grid-cols-[2rem_minmax(0,1fr)] gap-3 py-4">
              <span className="text-xl font-extrabold text-risk">{i + 1}</span>
              <div>
                <h3 className="text-lg font-bold">{f.label}</h3>
                {f.evidence && <p className="mt-1 max-w-measure font-serif text-lg">{f.evidence}</p>}
                <p className="mt-1 text-sm text-muted">
                  {FLAG_GROUP_LABELS[f.group]}
                  {f.strength < 1 ? ` · forca ${formatNumber(f.strength, 2)}` : ""}
                  {f.weight !== null ? ` · pesha ${formatNumber(f.weight, 2)}` : ""} ·{" "}
                  <Link to={searchLink({ flag: f.code })} className="link">
                    tenderë të tjerë me këtë sinjal
                  </Link>
                </p>
              </div>
            </li>
          ))}
        </ol>
      )}
      {quiet.length > 0 && (
        <details className="text-base">
          <summary className="cursor-pointer font-semibold text-muted hover:text-text">
            + {quiet.length} tregues që nuk u ndezën
          </summary>
          <ul className="mt-3 grid gap-1.5 sm:grid-cols-2">
            {quiet.map((f) => (
              <li key={f.code} className="flex items-start gap-2 text-muted">
                <Check className="mt-1 size-4 shrink-0" aria-hidden="true" />
                {f.label}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function NetworkEvidence({ d }: { d: TenderDetail }) {
  const n = d.network;
  if (!n) return <p className="text-base text-muted">Rrjeti nuk është llogaritur ende.</p>;
  const conc: [ReactNode, string][] = [
    [<Term key="h" t="HHI" />, formatNumber(n.concentration.buyer_hhi, 2)],
    [`${n.concentration.top_k ?? 3} furnitorët kryesorë`, formatPercent(n.concentration.buyer_topk_share)],
    ["Pjesa e fituesit", formatPercent(n.concentration.winner_share_value, 1)],
    [
      <Term key="e" t="furnitorë efektivë">
        Furnitorë efektivë
      </Term>,
      formatNumber(n.concentration.effective_suppliers, 1),
    ],
  ];
  return (
    <div className="grid gap-6 md:grid-cols-3">
      <div className="space-y-2">
        <p className="text-sm font-semibold text-muted">
          <Term t="rotacion">Rotacioni</Term> i ofertave
        </p>
        {n.rotation.flag && n.rotation.group ? (
          <div className="border-l-4 border-risk bg-risk-bg px-4 py-3 text-base">
            <p className="font-bold">Rotacion i mundshëm</p>
            <p>
              me{" "}
              {n.rotation.group.members
                .filter((m) => m.id !== d.tender.winner?.id)
                .map((m, k) => (
                  <span key={m.id}>
                    {k > 0 && " dhe "}
                    <EntityLink to={`/kompanite/${m.id}`}>{m.name}</EntityLink>
                  </span>
                ))}
            </p>
            <p className="mt-1 text-sm text-muted">
              Radhë {n.rotation.group.members.map((m) => m.turns ?? "?").join(" + ")} ·{" "}
              {formatNumber(n.rotation.group.tenders.length)} tenderë · p ={" "}
              {formatNumber(n.rotation.group.p_adjusted, 3)}
            </p>
          </div>
        ) : n.rotation.flag ? (
          <div className="border-l-4 border-risk bg-risk-bg px-4 py-3 text-base">
            <p className="font-bold">Rotacion i mundshëm</p>
            <p>
              me{" "}
              {n.rotation.partner ? (
                <EntityLink to={`/kompanite/${n.rotation.partner.id}`}>{n.rotation.partner.name}</EntityLink>
              ) : (
                "një kompani tjetër"
              )}
              {n.rotation.pair &&
                ` · ${n.rotation.pair.wins_a} + ${n.rotation.pair.wins_b} fitore, radhitje ${formatPercent(n.rotation.pair.alternation)}, p = ${formatNumber(n.rotation.pair.p_chance, 3)}`}
            </p>
          </div>
        ) : (
          <p className="text-base">Asnjë rotacion i gjetur.</p>
        )}
      </div>
      <div className="space-y-2">
        <p className="text-sm font-semibold text-muted">Pronarë të përbashkët</p>
        {n.shared_owner.flag ? (
          <ul className="space-y-1 border-l-4 border-risk bg-risk-bg px-4 py-3 text-base">
            {n.shared_owner.pairs.map(([a, b]) => (
              <li key={`${a.id}-${b.id}`}>
                <EntityLink to={`/kompanite/${a.id}`}>{a.name}</EntityLink> dhe{" "}
                <EntityLink to={`/kompanite/${b.id}`}>{b.name}</EntityLink> ofertuan të dyja
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-base">Asnjë çift ofertuesish me pronar të përbashkët.</p>
        )}
      </div>
      <div className="space-y-2">
        <p className="text-sm font-semibold text-muted">Përqendrimi i blerësit</p>
        <dl className="grid grid-cols-2 gap-3">
          {conc.map(([k, v], i) => (
            <div key={i}>
              <dt className="text-sm text-muted">{k}</dt>
              <dd className="text-lg font-bold">{v}</dd>
            </div>
          ))}
        </dl>
      </div>
    </div>
  );
}

function Bids({ d }: { d: TenderDetail }) {
  return (
    <ul className="divide-y divide-border border-y border-border">
      {d.bids.map((b) => (
        <li key={b.company.id} className="flex flex-wrap items-baseline gap-x-4 gap-y-1 py-3">
          <span className="w-6 font-bold text-muted">{b.rank ?? "–"}</span>
          <span className="min-w-0 flex-1">
            <EntityLink to={`/kompanite/${b.company.id}`}>{b.company.name}</EntityLink>
            {b.is_winner && <span className="ml-2 border border-rule px-1.5 py-0.5 text-sm font-semibold">fitues</span>}
            {b.is_disqualified && <span className="ml-2 text-sm text-muted">skualifikuar</span>}
            <span className="block text-sm text-muted">
              <Term t="NIPT" /> {b.company.nipt ?? MISSING}
            </span>
          </span>
          <span className="font-bold">{formatLek(b.value)}</span>
        </li>
      ))}
    </ul>
  );
}

function AnalysisColumn({ title, a }: { title: string; a: DocumentAnalysis | undefined }) {
  return (
    <div className="space-y-3">
      <h4 className="text-sm font-bold tracking-[0.07em] text-muted uppercase">{title}</h4>
      {!a ? (
        <p className="text-base text-muted">Pa analizë në këtë mënyrë.</p>
      ) : (
        <>
          {a.fallback_reason && <p className="text-sm text-muted">U përdorën rregullat: {a.fallback_reason}</p>}
          <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-5 gap-y-1.5 text-base">
            <dt className="text-muted">Artikulli</dt>
            <dd className="font-semibold">{a.item ?? MISSING}</dd>
            <dt className="text-muted">Sasia</dt>
            <dd className="font-semibold">
              {a.quantity !== null ? `${formatNumber(a.quantity)} ${a.unit ?? ""}` : "nuk u gjet"}
            </dd>
            <dt className="text-muted">Çmimi për njësi</dt>
            <dd className="font-semibold">{a.unit_price !== null ? formatLek(a.unit_price) : MISSING}</dd>
          </dl>
          {a.quantity_evidence && (
            <p className="border-l-2 border-border pl-3 font-serif text-base text-muted">«{a.quantity_evidence}»</p>
          )}
          <p className="text-sm text-muted">
            {MODE_LABELS[a.mode]}
            {a.llm_model ? ` · ${a.llm_model}` : ""} · çmimi për njësi = oferta fituese / sasia
          </p>
        </>
      )}
    </div>
  );
}

function DocumentSection({ id }: { id: number }) {
  const doc = useQuery({
    queryKey: ["tender-document", id],
    queryFn: () => api<TenderDocument>(`/api/tenders/${id}/document`),
    retry: false,
  });
  if (doc.isPending) return <SkeletonLines />;
  if (doc.isError) return <Alert tone="danger">{doc.error.message}</Alert>;
  const llm = doc.data.analyses.find((a) => a.mode === "llm");
  const rules = doc.data.analyses.find((a) => a.mode === "rules");
  // Requirements tailored to one brand, found by either method (each sentence once).
  const tailored = [...(llm?.tailored_requirements ?? []), ...(rules?.tailored_requirements ?? [])].filter(
    (r, i, all) => all.findIndex((x) => x.text === r.text) === i,
  );
  return (
    <div className="space-y-6">
      {tailored.length > 0 ? (
        <div className="space-y-3">
          {tailored.map((r, i) => (
            <blockquote key={i} className="border-l-4 border-risk bg-risk-bg px-5 py-4">
              <p className="font-serif text-xl leading-snug">«{r.text}»</p>
              <footer className="mt-2 text-sm text-muted">
                Kërkesë që duket e shkruar për një markë{r.brand ? ` (${r.brand})` : ""} · {r.reason}
              </footer>
            </blockquote>
          ))}
        </div>
      ) : (
        <p className="text-base">Asnjë kërkesë e shkruar për një markë të vetme.</p>
      )}
      <div className="grid gap-6 border-t-2 border-rule pt-4 md:grid-cols-2 md:divide-x md:divide-border">
        <AnalysisColumn title="Modeli gjuhësor (Gemini)" a={llm} />
        <div className="md:pl-6">
          <AnalysisColumn title="Rregullat" a={rules} />
        </div>
      </div>
      <details className="text-base">
        <summary className="cursor-pointer font-semibold text-muted hover:text-text">
          + Teksti i dokumentit ({doc.data.document.key})
        </summary>
        <pre className="mt-3 max-h-96 overflow-auto bg-surface-2 p-4 font-serif text-base whitespace-pre-wrap">
          {doc.data.document.text}
        </pre>
        <p className="mt-1 text-sm text-muted">{doc.data.note}</p>
      </details>
    </div>
  );
}

function Rail({ d }: { d: TenderDetail }) {
  const t = d.tender;
  const sub = d.subsector;
  const rows: [ReactNode, ReactNode][] = [
    [
      "Blerësi",
      t.institution ? (
        <EntityLink to={`/institucionet/${t.institution.id}`}>{t.institution.name}</EntityLink>
      ) : (
        MISSING
      ),
    ],
    ["Fituesi", t.winner ? <EntityLink to={`/kompanite/${t.winner.id}`}>{t.winner.name}</EntityLink> : MISSING],
    ["Oferta fituese", formatLek(t.value)],
    [
      <Term key="f" t="fondi limit">
        Fondi limit
      </Term>,
      formatLek(t.ceiling),
    ],
    ["Ofertues", formatNumber(t.num_bidders)],
    ["Procedura", t.procedure ?? MISSING],
    ["Kontrata", t.contract_type ?? MISSING],
    ["Shpallur", formatDate(t.announced_on)],
    ["Afati i ofertave", formatDateTime(t.submission_deadline)],
    ["Fituesi u shpall", formatDate(t.awarded_on)],
    ["Statusi", t.status ?? MISSING],
  ];
  return (
    <aside className="space-y-10 lg:sticky lg:top-24 lg:self-start" aria-label="Faktet e tenderit">
      <div>
        <h2 className="rule-top-thin pt-3 text-sm font-bold tracking-[0.08em] uppercase">Faktet</h2>
        <dl className="mt-1">
          {rows.map(([k, v], i) => (
            <div key={i} className="grid grid-cols-[8.5rem_minmax(0,1fr)] gap-3 border-b border-border py-2.5">
              <dt className="text-sm text-muted">{k}</dt>
              <dd className="text-base font-semibold">{v}</dd>
            </div>
          ))}
        </dl>
      </div>
      <div>
        <h2 className="rule-top-thin pt-3 text-sm font-bold tracking-[0.08em] uppercase">
          <Term t="nënsektori">Nënsektori</Term>
        </h2>
        <dl className="mt-2 space-y-2 text-base">
          <div>
            <dt className="text-sm text-muted">Rregullat (përdoren nga modeli)</dt>
            <dd className="font-semibold">{sub.rules?.name ?? MISSING}</dd>
          </div>
          <div>
            <dt className="text-sm text-muted">
              Klasifikuesi (<Term t="TF-IDF" />)
            </dt>
            <dd className="font-semibold">
              {sub.classifier
                ? `${sub.classifier.name} (${formatPercent(sub.classifier.confidence)} siguri)`
                : "pa etiketë"}
            </dd>
          </div>
        </dl>
        {sub.agree === false && (
          <p className="mt-3 border-l-4 border-info bg-info-bg px-3 py-2 text-sm">
            Klasifikuesi nuk pajtohet. Modeli përdor rregullat: në testin me shabllone të paparë ishin më të saktë (67%
            kundrejt 51%).
          </p>
        )}
        {sub.agree === true && <p className="mt-2 text-sm text-muted">Të dyja metodat pajtohen.</p>}
      </div>
      <div className="space-y-2">
        <h2 className="rule-top-thin pt-3 text-sm font-bold tracking-[0.08em] uppercase">Shiko edhe</h2>
        {t.institution && (
          <Link to={NETWORK_LINK.institution(t.institution.id)} className="link flex items-center gap-2 font-semibold">
            <Network className="size-4" aria-hidden="true" /> Blerësi në rrjet
          </Link>
        )}
        {t.winner && (
          <Link to={NETWORK_LINK.company(t.winner.id)} className="link flex items-center gap-2 font-semibold">
            <Network className="size-4" aria-hidden="true" /> Fituesi në rrjet
          </Link>
        )}
        {t.institution && (
          <Link to={searchLink({ institution: t.institution.id })} className="link block font-semibold">
            Tenderë të tjerë të blerësit
          </Link>
        )}
      </div>
    </aside>
  );
}

export function TenderDetailPage() {
  const { id } = useParams();
  const me = useMe();
  const labelling = canLabel(me.data);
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
  const year = t.announced_on?.slice(0, 4);
  const fired = d.flags.filter((f) => f.triggered).length;

  return (
    <article className="mx-auto max-w-story space-y-12">
      <header className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_24rem] lg:items-end lg:gap-16 3xl:grid-cols-[minmax(0,1fr)_26rem]">
        <div className="space-y-4">
          <p className="flex flex-wrap items-center gap-x-2 text-sm font-semibold text-muted">
            <Link to="/tenderet" className="inline-flex items-center gap-1 hover:text-text">
              <ArrowLeft className="size-4" aria-hidden="true" /> Tenderët
            </Link>
            <span aria-hidden="true">·</span> {t.key}
            {d.subsector.rules && (
              <>
                <span aria-hidden="true">·</span> {d.subsector.rules.name}
              </>
            )}
            {year && (
              <>
                <span aria-hidden="true">·</span> {year}
              </>
            )}
          </p>
          <h1 className="text-4xl font-extrabold tracking-[-0.04em] sm:text-5xl lg:text-[4rem] lg:leading-none">
            {t.title ?? t.key}
          </h1>
          <Lede d={d} />
          <DossierButton tenderId={t.id} />
        </div>
        <Verdict d={d} labelling={labelling} />
      </header>

      <div className="grid gap-12 lg:grid-cols-[minmax(0,1fr)_22rem] lg:gap-16 3xl:grid-cols-[minmax(0,1fr)_26rem]">
        <div className="min-w-0 space-y-14">
          <section aria-labelledby="pse">
            <SectionHead id="pse" title="Pse?" description="Sa i shton rezultatit secila arsye." />
            {r && r.reasons.length > 0 ? (
              <Reasons reasons={r.reasons} />
            ) : (
              <p className="text-base text-muted">Pa arsye të ruajtura.</p>
            )}
          </section>

          <section aria-labelledby="provat">
            <SectionHead
              id="provat"
              title="Provat"
              description={`${fired} nga ${d.flags.length} treguesit u ndezën.`}
            />
            <Evidence flags={d.flags} />
            <div className="mt-12 space-y-12">
              <div>
                <SectionHead title="Nga rrjeti i kompanive" as="h3" thin />
                <NetworkEvidence d={d} />
              </div>
              <div>
                <SectionHead title={`Ofertat (${d.bids.length})`} as="h3" thin />
                <Bids d={d} />
              </div>
              {d.appeals.length > 0 && (
                <div>
                  <SectionHead
                    title={
                      <>
                        Ankesat në <Term t="KPP" /> ({d.appeals.length})
                      </>
                    }
                    as="h3"
                    thin
                  />
                  <ul className="divide-y divide-border border-y border-border text-base">
                    {d.appeals.map((a, i) => (
                      <li key={i} className="flex flex-wrap justify-between gap-2 py-3">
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
                        <span className={cx("text-sm font-semibold", a.upheld ? "text-risk" : "text-muted")}>
                          {a.upheld === true ? "e pranuar" : a.upheld === false ? "e refuzuar" : "pa vendim të qartë"}
                          {a.decision_type ? ` (${a.decision_type})` : ""}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          </section>

          <section aria-labelledby="dokumenti">
            <SectionHead
              id="dokumenti"
              title="Dokumenti"
              description="Çfarë kërkon dokumenti i kritereve."
            />
            {d.document.available ? (
              <DocumentSection id={t.id} />
            ) : (
              <p className="font-serif text-lg text-muted">
                Ky tender nuk ka dokument kriteresh. Dokumente sintetike ka vetëm për 300 tenderë furnizimi.
              </p>
            )}
          </section>

          <section aria-label="Ma shpjego">
            <ExplainPanel tenderId={t.id} />
          </section>

          {labelling && (
            <section aria-labelledby="vleresimi" className="scroll-mt-24">
              <SectionHead
                id="vleresimi"
                title="Vlerësimi i analistit"
                description="Pasi i keni parë provat: a duket ky tender vërtet i dyshimtë?"
              />
              <LabelPanel tenderId={t.id} />
            </section>
          )}
        </div>

        <Rail d={d} />
      </div>
      {r && (
        <p className="flex items-center gap-2 text-sm text-muted">
          <LevelMeter level={r.level} /> Modeli <code className="font-mono">{r.model_version}</code>
        </p>
      )}
    </article>
  );
}
