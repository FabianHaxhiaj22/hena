import { useQuery } from "@tanstack/react-query";
import { Building2, FileText, Gavel, Landmark } from "lucide-react";
import { Disclaimer } from "../components/Brand";
import { ProvenanceBadge } from "../components/ProvenanceBadge";
import { Alert } from "../components/ui/Alert";
import { Card, CardHeader } from "../components/ui/Card";
import { Spinner } from "../components/ui/Spinner";
import { api, type Origin, type Overview } from "../lib/api";
import { useMe } from "../lib/auth";
import { formatNumber } from "../lib/format";
import { ORIGIN_DESCRIPTIONS } from "../lib/provenance";

const STATS: { key: keyof Overview; label: string; icon: typeof FileText }[] = [
  { key: "tenders", label: "Tenderë", icon: FileText },
  { key: "institutions", label: "Institucione", icon: Landmark },
  { key: "companies", label: "Kompani", icon: Building2 },
  { key: "appeals", label: "Ankesa në KPP", icon: Gavel },
];

const ROADMAP = [
  {
    phase: "Faza 2",
    title: "Të dhënat reale",
    body: "Tenderët e shëndetësisë nga openprocurement.al (që nga 2016), ankesat e KPP dhe të dhënat e kompanive sipas NIPT.",
  },
  {
    phase: "Faza 3",
    title: "Shtresa analitike",
    body: "Klasifikimi në nënsektorë, treguesit e rrezikut, çmimet për njësi të nxjerra nga dokumentet, rezultati 0–100 dhe rrjeti kompani–institucion.",
  },
  {
    phase: "Faza 4",
    title: "Platforma e plotë",
    body: "Kërkimi dhe filtrat, profili i kompanisë, renditja e institucioneve, Sandbox, metodologjia dhe eksporti CSV.",
  },
];

export function DashboardPage() {
  const me = useMe();
  const overview = useQuery({
    queryKey: ["stats", "overview"],
    queryFn: () => api<Overview>("/api/stats/overview"),
  });
  const empty = overview.data && Object.values(overview.data).every((v) => v === 0);

  return (
    <div className="space-y-8">
      <header className="space-y-1">
        <p className="text-sm text-muted">
          Mirë se vini{me.data?.display_name ? `, ${me.data.display_name}` : ""}
        </p>
        <h1 className="text-2xl font-semibold tracking-tight">Paneli</h1>
        <Disclaimer />
      </header>

      <section aria-label="Përmbledhje" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {STATS.map(({ key, label, icon: Icon }) => (
          <Card key={key} className="p-4">
            <div className="flex items-center justify-between text-muted">
              <span className="text-sm">{label}</span>
              <Icon className="size-4" aria-hidden="true" />
            </div>
            <div className="mt-3 flex items-end justify-between gap-2">
              <span className="text-2xl font-semibold tabular-nums">
                {overview.isPending ? (
                  <Spinner className="size-5 text-muted" />
                ) : (
                  formatNumber(overview.data?.[key])
                )}
              </span>
              <ProvenanceBadge origin="real" />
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
          Baza e të dhënave është gati, por tubacioni i të dhënave (Faza 2) nuk është ekzekutuar
          ende.
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardHeader title="Plani i zhvillimit" description="Çfarë vjen në fazat e ardhshme." />
          <ol className="divide-y divide-border">
            {ROADMAP.map((r) => (
              <li key={r.phase} className="flex gap-4 px-5 py-4">
                <span className="mt-0.5 h-fit shrink-0 rounded-md bg-surface-2 px-2 py-0.5 text-xs font-medium text-muted">
                  {r.phase}
                </span>
                <div>
                  <p className="font-medium">{r.title}</p>
                  <p className="text-sm text-muted">{r.body}</p>
                </div>
              </li>
            ))}
          </ol>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader
            title="Prejardhja e të dhënave"
            description="Çdo vlerë në platformë mban një nga këto shenja."
          />
          <ul className="space-y-4 px-5 py-4">
            {(["real", "derived", "simulated"] as Origin[]).map((o) => (
              <li key={o} className="space-y-1.5">
                <ProvenanceBadge origin={o} />
                <p className="text-sm text-muted">{ORIGIN_DESCRIPTIONS[o]}</p>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  );
}
