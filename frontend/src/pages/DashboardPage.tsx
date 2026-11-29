import { useQuery } from "@tanstack/react-query";
import { Building2, FileText, Gavel, Landmark } from "lucide-react";
import { ExplainCard } from "../components/ExplainCard";
import { Alert } from "../components/ui/Alert";
import { Card, CardHeader } from "../components/ui/Card";
import { Spinner } from "../components/ui/Spinner";
import { api, type Overview } from "../lib/api";
import { useMe } from "../lib/auth";
import { formatNumber } from "../lib/format";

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
    status: "active",
  },
  {
    phase: "Faza 4",
    title: "Platforma e plotë",
    body: "Kërkimi dhe filtrat, profili i kompanisë, renditja e institucioneve, rrjeti dhe eksporti CSV.",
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
