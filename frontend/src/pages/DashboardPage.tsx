import { useQuery } from "@tanstack/react-query";
import { Building2, FileText, Gavel, Landmark } from "lucide-react";
import { Link } from "react-router";
import { BarList, LevelBar } from "../components/charts";
import { ExplainCard } from "../components/ExplainCard";
import { SectionCard, YearChart } from "../components/Profile";
import { TenderTable } from "../components/TenderTable";
import { Alert } from "../components/ui/Alert";
import { Card, CardHeader } from "../components/ui/Card";
import { Spinner } from "../components/ui/Spinner";
import { api, type Overview } from "../lib/api";
import { useMe } from "../lib/auth";
import { formatNumber, formatPercent } from "../lib/format";
import { FLAG_SHORT, searchLink, type Dashboard } from "../lib/platform";

const STATS: { key: keyof Overview; label: string; icon: typeof FileText }[] = [
  { key: "tenders", label: "Tenderë", icon: FileText },
  { key: "institutions", label: "Institucione", icon: Landmark },
  { key: "companies", label: "Kompani", icon: Building2 },
  { key: "appeals", label: "Ankesa në KPP", icon: Gavel },
];

type Status = "done" | "active" | "planned";

const STATUS: Record<Status, { label: string; cls: string }> = {
  done: { label: "Përfunduar", cls: "bg-success-bg text-success" },
  active: { label: "Në punë", cls: "bg-warning-bg text-warning" },
  planned: { label: "E planifikuar", cls: "bg-surface-2 text-muted" },
};

const ROADMAP: {
  phase: string;
  title: string;
  body: string;
  status: Status;
}[] = [
  {
    phase: "Faza 2",
    title: "Të dhënat sintetike",
    body: "Tenderë, institucione, kompani dhe ankesa fiktive, të kalibruara sipas statistikave reale të prokurimeve të shëndetësisë 2013–2025.",
    status: "done",
  },
  {
    phase: "Faza 3",
    title: "Shtresa analitike",
    body: 'Treguesit e rrezikut, Isolation Forest, rezultati 0–100 me arsye (SHAP), rrjeti kompani–institucion, klasifikuesi i nënsektorëve, analiza e dokumenteve dhe "Ma shpjego".',
    status: "done",
  },
  {
    phase: "Faza 4a",
    title: "Platforma e plotë",
    body: "Kërkimi i tenderëve me filtra dhe eksport CSV, faqja e tenderit, profili i kompanisë, renditja e institucioneve, lidhjet me rrjetin.",
    status: "active",
  },
  {
    phase: "Faza 4b",
    title: "Dizajni vizual",
    body: "Pamja përfundimtare e platformës.",
    status: "planned",
  },
];

export function DashboardPage() {
  const me = useMe();
  const overview = useQuery({
    queryKey: ["stats", "overview"],
    queryFn: () => api<Overview>("/api/stats/overview"),
  });
  const empty =
    overview.data && Object.values(overview.data).every((v) => v === 0);

  return (
    <div className="space-y-8">
      <header className="space-y-1">
        <p className="text-sm text-muted">
          Mirë se vini{me.data?.display_name ? `, ${me.data.display_name}` : ""}
        </p>
        <h1 className="text-2xl font-semibold tracking-tight">Paneli</h1>
      </header>

      <section
        aria-label="Përmbledhje"
        className="grid grid-cols-2 gap-3 lg:grid-cols-4"
      >
        {STATS.map(({ key, label, icon: Icon }) => (
          <Card key={key} className="p-4">
            <div className="flex items-center justify-between text-muted">
              <span className="text-sm">{label}</span>
              <Icon className="size-4" aria-hidden="true" />
            </div>
            <div className="mt-3">
              <span className="text-2xl font-semibold tabular-nums">
                {overview.isPending ? (
                  <Spinner className="size-5 text-muted" />
                ) : (
                  formatNumber(overview.data?.[key])
                )}
              </span>
            </div>
          </Card>
        ))}
      </section>

      {overview.isError && (
        <Alert tone="danger" title="Statistikat nuk u ngarkuan">
          {overview.error.message}
        </Alert>
      )}
      {empty && (
        <Alert tone="info" title="Ende pa të dhëna">
          Të dhënat sintetike nuk janë ngarkuar ende në bazën e të dhënave.
        </Alert>
      )}

      <Summary />

      <ExplainCard />

      <div>
        <Card>
          <CardHeader
            title="Plani i zhvillimit"
            description="Ku ndodhet projekti."
          />
          <ol className="divide-y divide-border">
            {ROADMAP.map((r) => (
              <li key={r.phase} className="flex gap-4 px-5 py-4">
                <span className="mt-0.5 h-fit shrink-0 rounded-md bg-surface-2 px-2 py-0.5 text-xs font-medium text-muted">
                  {r.phase}
                </span>
                <div>
                  <p className="flex flex-wrap items-center gap-2 font-medium">
                    {r.title}
                    <span
                      className={`rounded-full px-2 py-0.5 text-xs font-medium ${STATUS[r.status].cls}`}
                    >
                      {STATUS[r.status].label}
                    </span>
                  </p>
                  <p className="text-sm text-muted">{r.body}</p>
                </div>
              </li>
            ))}
          </ol>
        </Card>
      </div>
    </div>
  );
}

function Summary() {
  const q = useQuery({
    queryKey: ["stats", "dashboard"],
    queryFn: () => api<Dashboard>("/api/stats/dashboard"),
  });
  if (q.isPending)
    return (
      <div className="flex justify-center p-6 text-muted">
        <Spinner />
      </div>
    );
  if (q.isError)
    return (
      <Alert tone="danger" title="Përmbledhja nuk u ngarkua">
        {q.error.message}
      </Alert>
    );
  const d = q.data;
  if (!d.model_version)
    return (
      <Alert tone="info" title="Modeli i rrezikut nuk është llogaritur ende">
        Ekzekutoni <code>python -m app.risk.run</code> në backend.
      </Alert>
    );
  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-2">
        <SectionCard
          title="Nivelet e rrezikut"
          description="Rezultati është renditje brenda nënsektorit: 10% më të rrezikshmit janë «i lartë», 20% pasardhës «i mesëm»."
          action={
            <Link to="/tenderet?level=larte" className="text-sm text-primary underline-offset-2 hover:underline">
              Rrezik i lartë →
            </Link>
          }
        >
          <div className="space-y-4">
            <LevelBar levels={d.levels} />
            <p className="text-sm">
              <span className="font-semibold tabular-nums">{formatNumber(d.with_flag)}</span>{" "}
              <span className="text-muted">
                nga {formatNumber(d.scored)} tenderë ({formatPercent(d.with_flag / d.scored)}) kanë
                të paktën një tregues të ndezur.
              </span>
            </p>
          </div>
        </SectionCard>
        <SectionCard title="Tenderët sipas vitit" description="Numri i tenderëve të shpallur çdo vit.">
          <YearChart rows={d.by_year} noun="Tenderë" />
        </SectionCard>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <SectionCard
          title="Sa shpesh ndizet secili tregues"
          description="Pjesa e tenderëve ku u ndez treguesi. Klikoni për t'i parë."
        >
          <BarList
            max={1}
            items={d.flags.map((f) => ({
              key: f.code,
              label: FLAG_SHORT[f.code] ?? f.label,
              title: f.label,
              value: f.share ?? 0,
              display: `${formatNumber(f.count)} · ${formatPercent(f.share, 1)}`,
              to: searchLink({ flag: f.code }),
            }))}
          />
        </SectionCard>
        <SectionCard title="Nënsektorët" description="Numri i tenderëve sipas nënsektorit (rregullat me fjalë kyçe).">
          <BarList
            items={d.subsectors.map((s) => ({
              key: s.code,
              label: s.name,
              value: s.tenders,
              display: formatNumber(s.tenders),
              sub: `${formatPercent(s.single_bid_share)} me një ofertues`,
              to: searchLink({ subsector: s.code }),
            }))}
          />
        </SectionCard>
      </div>

      <SectionCard
        title="Tenderët me rrezikun më të lartë"
        action={
          <Link to="/tenderet" className="text-sm text-primary underline-offset-2 hover:underline">
            Të gjithë tenderët →
          </Link>
        }
      >
        <div className="-mx-5 -my-4">
          <TenderTable items={d.top_tenders} />
        </div>
      </SectionCard>

      <SectionCard
        title="Institucionet me rrezikun mesatar më të lartë"
        description="Ndër institucionet me të paktën 10 tenderë."
        action={
          <Link to="/institucionet" className="text-sm text-primary underline-offset-2 hover:underline">
            Renditja e plotë →
          </Link>
        }
      >
        <BarList
          max={100}
          items={d.top_institutions.map((i) => ({
            key: i.id,
            label: i.name,
            value: i.avg_score ?? 0,
            display: formatNumber(i.avg_score, 1),
            sub: `${formatNumber(i.tenders)} tenderë · ${formatPercent(i.single_bid_share)} me një ofertues · HHI ${formatNumber(i.hhi, 2)}`,
            to: `/institucionet/${i.id}`,
          }))}
        />
      </SectionCard>
    </div>
  );
}
