import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { Link } from "react-router";
import { StatTile } from "../components/charts";
import { FlagChips, RiskLevel } from "../components/RiskLevel";
import { Term } from "../components/Term";
import { Alert, EmptyState, Note } from "../components/ui/Alert";
import { PageHeader, SectionHead } from "../components/ui/Card";
import { cx } from "../components/ui/cx";
import { PageLoader, SkeletonLines } from "../components/ui/Spinner";
import { RequireRole } from "../layout/guards";
import { api } from "../lib/api";
import { useMe } from "../lib/auth";
import {
  confirmedShare,
  EXPORT_PATH,
  FEEDBACK_ROLES,
  LABELS,
  type CountBlock,
  type FeedbackSummary,
  type ReviewQueue,
} from "../lib/feedback";
import { formatNumber, formatPercent, MISSING } from "../lib/format";

const TH = "py-2.5 pr-4 font-semibold";
const TD = "py-3 pr-4";

function ReviewNext() {
  const q = useQuery(REVIEW_QUEUE);
  return (
    <section aria-labelledby="shqyrto">
      <SectionHead
        id="shqyrto"
        title="Shqyrto më pas"
        description="Tenderët afër pragut (90), ku modeli është më pak i sigurt."
      />
      {q.isPending && <SkeletonLines />}
      {q.isError && <Alert tone="danger">{q.error.message}</Alert>}
      {q.data && q.data.items.length === 0 && (
        <EmptyState title="Asgjë për të shqyrtuar">
          I keni vlerësuar të gjithë tenderët afër pragut, ose modeli nuk është llogaritur ende.
        </EmptyState>
      )}
      {q.data && q.data.items.length > 0 && (
        <ol className="divide-y divide-border border-y border-border">
          {q.data.items.map((t, i) => (
            <li key={t.id} className="grid grid-cols-[2rem_minmax(0,1fr)] gap-x-3 gap-y-1 py-3.5 sm:grid-cols-[2rem_minmax(0,1fr)_11rem_12rem]">
              <span className="text-lg font-extrabold text-muted">{i + 1}</span>
              <div className="min-w-0">
                <Link to={`/tenderet/${t.id}`} className="font-semibold link-slide">
                  {t.title ?? t.key}
                </Link>
                <p className="text-sm text-muted">
                  {t.key}
                  {t.institution ? ` · ${t.institution.name}` : ""}
                  {t.subsector ? ` · ${t.subsector.name}` : ""}
                </p>
              </div>
              <div className="col-start-2 sm:col-start-auto">
                {/* One decimal: near the threshold, 89,9 and 90,1 are on different sides. */}
                <RiskLevel level={t.level} score={t.score} decimals={1} />
                <p className="text-sm text-muted">
                  {formatNumber(t.distance, 1)} {t.side === "mbi" ? "mbi" : "nën"} pragun
                </p>
              </div>
              <div className="col-start-2 space-y-1 sm:col-start-auto">
                <FlagChips codes={t.flags} max={2} />
                {t.n_labels > 0 && <p className="text-sm text-muted">1 analist e ka vlerësuar</p>}
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

const REVIEW_QUEUE = { queryKey: ["feedback", "next", 15], queryFn: () => api<ReviewQueue>("/api/feedback/next?limit=15") };

/** No labels yet: one calm message and the way in, instead of a row of zeros. */
function FirstReview() {
  const q = useQuery(REVIEW_QUEUE);
  const first = q.data?.items[0];
  return (
    <div className="border-y border-border">
      <EmptyState title="Ende pa vlerësime">
        <p>Vlerësimi bëhet në fund të faqes së tenderit.</p>
        {first && (
          <Link
            to={`/tenderet/${first.id}#vleresimi`}
            className="mt-4 inline-flex h-11 items-center gap-2 rounded-[3px] bg-primary px-4 font-sans text-base font-semibold text-primary-fg transition-colors hover:bg-primary-hover"
          >
            Shqyrto tenderin e parë
          </Link>
        )}
      </EmptyState>
    </div>
  );
}

function CountCells({ b }: { b: CountBlock }) {
  const share = confirmedShare(b);
  return (
    <>
      <td className={`${TD} text-right`}>{formatNumber(b.labelled)}</td>
      {LABELS.map((l) => (
        <td key={l.code} className={`${TD} text-right`}>
          {formatNumber(b[l.code])}
        </td>
      ))}
      <td className={`${TD} text-right font-bold`}>{share === null ? MISSING : formatPercent(share)}</td>
    </>
  );
}

function ModelComparison({ s }: { s: FeedbackSummary }) {
  const top = s.top[0];
  const sep = s.separation;
  return (
    <section aria-labelledby="modeli">
      <SectionHead
        id="modeli"
        title="Analistët dhe modeli"
      />
      {/* The headline sentence and the three figures share a row on wide screens; the table
          with the breakdown runs under both. */}
      <div className={cx("mb-8 grid gap-x-14 gap-y-8", top && "xl:grid-cols-[minmax(0,36rem)_minmax(0,1fr)]")}>
        {top && (
          <p className="max-w-measure font-serif text-xl leading-relaxed">
            Nga {top.k} tenderët me rezultatin më të lartë, analistët kanë vlerësuar {formatNumber(top.labelled)} dhe
            kanë konfirmuar {formatNumber(top.confirmed)} si të dyshimtë
            {top.false_alarm > 0 ? `; ${formatNumber(top.false_alarm)} ishin alarme të rreme` : ""}.
          </p>
        )}
        <div className="space-y-4">
          <div className="grid gap-6 sm:grid-cols-3">
            <StatTile
              label="Rezultati mesatar, të konfirmuarit"
              value={sep.mean_confirmed === null ? MISSING : formatNumber(sep.mean_confirmed, 0)}
              hint={`${formatNumber(sep.n_confirmed)} tenderë`}
            />
            <StatTile
              label="Rezultati mesatar, alarmet e rreme"
              value={sep.mean_false_alarm === null ? MISSING : formatNumber(sep.mean_false_alarm, 0)}
              hint={`${formatNumber(sep.n_false_alarm)} tenderë`}
            />
            <StatTile
              label={
                <>
                  <Term t="AUC" /> mbi tenderët e vlerësuar
                </>
              }
              value={sep.auc === null ? MISSING : formatNumber(sep.auc, 2)}
              hint="Sa shpesh një tender i konfirmuar ka rezultat më të lartë se një alarm i rremë."
            />
          </div>
          <Note tip="Tenderët e vlerësuar nuk janë zgjedhur rastësisht: shumë vijnë nga «Shqyrto më pas».">
            Si pajtohen analistët me modelin, jo saktësinë e modelit.
          </Note>
        </div>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[36rem] text-left text-base">
          <thead className="border-b-2 border-rule text-sm text-muted">
            <tr>
              <th className={TH}>Sipas modelit</th>
              <th className={`${TH} text-right`}>Të vlerësuar</th>
              {LABELS.map((l) => (
                <th key={l.code} className={`${TH} text-right`}>
                  {l.short}
                </th>
              ))}
              <th className={`${TH} text-right`} title="E konfirmuar / (e konfirmuar + alarm i rremë)">
                Konfirmuar
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {s.by_level.map((b) => (
              <tr key={b.code}>
                <td className={TD}>
                  Rrezik {b.label}
                </td>
                <CountCells b={b} />
              </tr>
            ))}
            {s.top.map((b) => (
              <tr key={b.k}>
                <td className={TD}>{b.k} tenderët e parë</td>
                <CountCells b={b} />
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Note
        className="mt-2"
        tip="Për çdo tender vlen mendimi i shumicës së analistëve; kur ndahen në mënyrë të barabartë, tenderi numërohet si i paqartë."
      >
        «Konfirmuar» = e konfirmuar / (e konfirmuar + alarm i rremë).
      </Note>
    </section>
  );
}

function Agreement({ s }: { s: FeedbackSummary }) {
  const a = s.agreement;
  return (
    <section aria-labelledby="pajtimi">
      <SectionHead
        id="pajtimi"
        title="Pajtimi mes analistëve"
        description="Sa pajtohen dy analistë përtej rastësisë."
      />
      {a.pairs.length === 0 ? (
        <EmptyState title="Ende asnjë tender me dy vlerësime">
          Pajtimi matet kur të paktën dy analistë kanë vlerësuar të njëjtët tenderë.
        </EmptyState>
      ) : (
        <div className="space-y-6">
          <div className="grid gap-6 sm:grid-cols-3">
            <StatTile
              label={<Term t="kappa">Kappa e Cohen-it</Term>}
              value={a.kappa === null ? MISSING : formatNumber(a.kappa, 2)}
              hint={a.words ?? "e papërcaktuar"}
            />
            <StatTile label="Tenderë me dy ose më shumë vlerësime" value={a.tenders_multi} />
            <StatTile label="Çifte analistësh" value={a.pairs.length} />
          </div>
          {a.method === "light" && (
            <p className="text-sm text-muted">
              Me më shumë se dy analistë, numri i përgjithshëm është mesatarja e kappa-s së çdo çifti.
            </p>
          )}
          <div className="overflow-x-auto">
            <table className="w-full min-w-[32rem] text-left text-base">
              <thead className="border-b-2 border-rule text-sm text-muted">
                <tr>
                  <th className={TH}>Analistët</th>
                  <th className={`${TH} text-right`}>Tenderë të përbashkët</th>
                  <th className={`${TH} text-right`}>Pajtohen</th>
                  <th className={`${TH} text-right`}>Kappa</th>
                  <th className={TH}>Lexohet si</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {a.pairs.map((p) => (
                  <tr key={`${p.a.id}-${p.b.id}`}>
                    <td className={TD}>
                      {p.a.name} dhe {p.b.name}
                    </td>
                    <td className={`${TD} text-right`}>{formatNumber(p.n)}</td>
                    <td className={`${TD} text-right`}>{formatPercent(p.observed)}</td>
                    <td className={`${TD} text-right font-bold`}>
                      {p.kappa === null ? MISSING : formatNumber(p.kappa, 2)}
                    </td>
                    <td className={TD}>
                      {p.words ?? "e papërcaktuar"}
                      {p.few && <span className="block text-sm text-muted">pak tenderë, ende e pasigurt</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  );
}

function Summary() {
  const q = useQuery({
    queryKey: ["feedback", "summary"],
    queryFn: () => api<FeedbackSummary>("/api/feedback/summary"),
  });
  if (q.isPending) return <PageLoader />;
  if (q.isError)
    return (
      <Alert tone="danger" title="Vlerësimet nuk u ngarkuan">
        {q.error.message}
      </Alert>
    );
  const s = q.data;
  const t = s.totals;
  return (
    <div className="space-y-14">
      <Note className="-mt-8">{s.notice}</Note>
      {t.labels === 0 ? (
        <FirstReview />
      ) : (
        <div className="grid grid-cols-2 gap-6 lg:grid-cols-6" aria-label="Numrat e vlerësimeve">
          <StatTile label="Vlerësime" value={t.labels} />
          <StatTile label="Tenderë të vlerësuar" value={t.tenders} hint={`nga ${formatNumber(t.scored_tenders)}`} />
          <StatTile label="Analistë" value={t.labelers} />
          {LABELS.map((l) => (
            <StatTile key={l.code} label={l.label} value={t.by_label[l.code]} />
          ))}
        </div>
      )}
      <ReviewNext />
      {t.labels > 0 && (
        <>
          <ModelComparison s={s} />
          {/* Agreement is the main story, who labelled is its sidebar: side by side from lg. */}
          <div className="grid gap-14 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <Agreement s={s} />
            <section aria-labelledby="kush">
              <SectionHead id="kush" title="Kush ka vlerësuar" as="h3" thin />
              <ul className="divide-y divide-border border-b border-border text-base">
                {s.labelers.map((u) => (
                  <li key={u.id} className="flex items-baseline justify-between gap-4 py-2">
                    <span className="min-w-0 font-semibold">{u.name}</span>
                    <span className="shrink-0 text-muted">{formatNumber(u.labels)} vlerësime</span>
                  </li>
                ))}
              </ul>
            </section>
          </div>
        </>
      )}
      {s.model_version && (
        <p className="text-sm text-muted">
          Modeli <code className="font-mono">{s.model_version}</code>
        </p>
      )}
    </div>
  );
}

export function FeedbackPage() {
  const me = useMe();
  return (
    <RequireRole roles={FEEDBACK_ROLES} user={me.data} message="Kjo faqe është vetëm për analistët dhe administratorët.">
      <div className="space-y-10">
        <PageHeader
          kicker="Vlerësimi njerëzor"
          title="Vlerësimet"
          action={
            <a
              href={EXPORT_PATH}
              download
              className="inline-flex h-10 items-center gap-2 border border-rule bg-surface px-3 text-base font-semibold hover:bg-surface-2"
            >
              <Download className="size-4" aria-hidden="true" />
              Eksporto CSV
            </a>
          }
        />
        <Summary />
      </div>
    </RequireRole>
  );
}
