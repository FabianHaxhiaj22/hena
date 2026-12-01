/** Pieces shared by the company and institution pages. */
import { Link } from "react-router";
import { fillYears } from "../lib/chart";
import { formatLek, formatNumber, formatPercent } from "../lib/format";
import type { RotationPair } from "../lib/network";
import { FLAG_SHORT, searchLink, type RiskOverview, type YearRow } from "../lib/platform";
import { BarList, ColumnChart, LevelBar } from "./charts";
import { Card, CardHeader } from "./ui/Card";

export function RiskOverviewCard({
  risk,
  title,
  description,
  filter,
}: {
  risk: RiskOverview;
  title: string;
  description: string;
  /** Search filter of these tenders, e.g. { company: 12 }: each indicator links to it. */
  filter: Record<string, number>;
}) {
  const fired = risk.flags.filter((f) => f.count > 0);
  return (
    <Card>
      <CardHeader title={title} description={description} />
      <div className="space-y-5 px-5 py-4">
        <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
          <p className="text-sm text-muted">
            Rezultati mesatar:{" "}
            <span className="text-lg font-semibold text-text tabular-nums">
              {formatNumber(risk.avg_score, 1)}
            </span>{" "}
            / 100
          </p>
          <p className="text-xs text-muted">mesatarja e të gjithë tenderëve është rreth 50</p>
        </div>
        <LevelBar levels={risk.levels} />
        <div>
          <p className="mb-2 text-xs font-medium text-muted">
            Treguesit që u ndezën më shpesh (pjesa e tenderëve)
          </p>
          <BarList
            empty="Asnjë tregues nuk u ndez."
            max={1}
            items={fired.slice(0, 6).map((f) => ({
              key: f.code,
              label: FLAG_SHORT[f.code] ?? f.label,
              title: f.label,
              value: f.share ?? 0,
              display: `${formatNumber(f.count)} · ${formatPercent(f.share)}`,
              to: searchLink({ ...filter, flag: f.code }),
            }))}
          />
        </div>
      </div>
    </Card>
  );
}

export function YearChart({ rows: given, noun }: { rows: YearRow[]; noun: string }) {
  const rows = fillYears(given);
  return (
    <ColumnChart
      label={`${noun} sipas vitit`}
      columns={rows.map((r) => ({
        key: r.year,
        label: String(r.year),
        value: r.tenders,
        tooltip: (
          <div className="space-y-0.5">
            <p className="font-semibold">{r.year}</p>
            <p>
              {formatNumber(r.tenders)} {noun.toLowerCase()}
            </p>
            <p className="text-muted">{formatLek(r.value)}</p>
            <p className="text-muted">Rreziku mesatar {formatNumber(r.avg_score, 1)}</p>
            <p className="text-muted">Rrezik i lartë: {formatNumber(r.high)}</p>
          </div>
        ),
      }))}
      table={{
        head: ["Viti", noun, "Vlera", "Rreziku mesatar", "Rrezik i lartë", "Një ofertues"],
        rows: rows.map((r) => [
          r.year,
          formatNumber(r.tenders),
          formatLek(r.value),
          formatNumber(r.avg_score, 1),
          formatNumber(r.high),
          formatPercent(r.single_bid_share),
        ]),
      }}
    />
  );
}

export function RotationList({ pairs, self }: { pairs: RotationPair[]; self?: number }) {
  if (pairs.length === 0)
    return <p className="text-sm text-muted">Asnjë çift me rotacion të mundshëm.</p>;
  return (
    <ul className="space-y-2 text-sm">
      {pairs.map((p) => {
        const other =
          self === p.company_a.id ? p.company_b : self === p.company_b.id ? p.company_a : null;
        return (
          <li key={p.id} className="rounded-lg bg-warning-bg px-3 py-2">
            {other ? (
              <p>
                me{" "}
                <Link to={`/kompanite/${other.id}`} className="text-primary underline-offset-2 hover:underline">
                  {other.name}
                </Link>{" "}
                te{" "}
                <Link
                  to={`/institucionet/${p.institution.id}`}
                  className="text-primary underline-offset-2 hover:underline"
                >
                  {p.institution.name}
                </Link>
              </p>
            ) : (
              <p>
                <Link to={`/kompanite/${p.company_a.id}`} className="text-primary underline-offset-2 hover:underline">
                  {p.company_a.name}
                </Link>{" "}
                dhe{" "}
                <Link to={`/kompanite/${p.company_b.id}`} className="text-primary underline-offset-2 hover:underline">
                  {p.company_b.name}
                </Link>
              </p>
            )}
            <p className="text-xs text-muted">
              {p.subsector.name} · {p.wins_a} + {p.wins_b} fitore · radhitje{" "}
              {formatPercent(p.alternation)} · p = {formatNumber(p.p_chance, 3)}
              {p.cover_bids ? ` · ${p.cover_bids} oferta mbuluese` : ""}
            </p>
          </li>
        );
      })}
    </ul>
  );
}

export function SectionCard({
  title,
  description,
  action,
  children,
}: {
  title: string;
  description?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <Card>
      <CardHeader title={title} description={description} action={action} />
      <div className="px-5 py-4">{children}</div>
    </Card>
  );
}
