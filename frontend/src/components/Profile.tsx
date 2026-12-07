/** Pieces shared by the company and institution pages. */
import { Link } from "react-router";
import { fillYears } from "../lib/chart";
import { formatLek, formatNumber, formatPercent } from "../lib/format";
import type { RotationGroup, RotationPair } from "../lib/network";
import { FLAG_SHORT, searchLink, type RiskOverview, type YearRow } from "../lib/platform";
import { BarList, ColumnChart, LevelBar } from "./charts";
import { SectionHead } from "./ui/Card";
import { Term } from "./Term";

export function RiskOverviewCard({
  risk,
  title,
  description,
  filter,
}: {
  risk: RiskOverview;
  title: string;
  description?: string;
  /** Search filter of these tenders, e.g. { company: 12 }: each indicator links to it. */
  filter: Record<string, number>;
}) {
  const fired = risk.flags.filter((f) => f.count > 0);
  return (
    <section>
      <SectionHead title={title} description={description} as="h3" thin />
      <div className="space-y-6">
        <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
          <p className="text-base text-muted">
            <Term t="rezultati">Rezultati</Term> mesatar:{" "}
            <span className="text-2xl font-extrabold text-text">
              {formatNumber(risk.avg_score, 1)}
            </span>{" "}
            / 100
          </p>
          <p className="text-sm text-muted">mesatarja e të gjithë tenderëve është rreth 50</p>
        </div>
        <LevelBar levels={risk.levels} />
        <div>
          <p className="mb-3 text-sm font-semibold text-muted">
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
    </section>
  );
}

export function YearChart({ rows: given, noun }: { rows: YearRow[]; noun: string }) {
  const rows = fillYears(given);
  return (
    <ColumnChart
      label={`${noun} sipas vitit`}
      highlightLabel="Rrezik i lartë"
      columns={rows.map((r) => ({
        key: r.year,
        label: String(r.year),
        value: r.tenders,
        highlight: r.high,
        tooltip: (
          <div className="space-y-0.5">
            <p className="font-semibold">{r.year}</p>
            <p>
              {formatNumber(r.tenders)} {noun.toLowerCase()}
            </p>
            <p className="text-muted">{formatLek(r.value)}</p>
            <p className="text-muted">Rreziku mesatar {formatNumber(r.avg_score, 1)}</p>
            <p className="font-semibold text-risk">Rrezik i lartë: {formatNumber(r.high)}</p>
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

/** Possible bid rotation as v3 judges it (graph 1.3): groups taking turns at one buyer. */
export function RotationGroupList({ groups, self }: { groups: RotationGroup[]; self?: number }) {
  if (groups.length === 0)
    return <p className="text-base text-muted">Asnjë grup me rotacion të mundshëm.</p>;
  return (
    <ul className="space-y-2 text-base">
      {groups.map((g) => {
        const others = g.members.filter((m) => m.id !== self);
        return (
          <li key={g.id} className="border-l-4 border-risk bg-risk-bg px-4 py-2.5">
            <p>
              {self ? "me " : ""}
              {others.map((m, k) => (
                <span key={m.id}>
                  {k > 0 && (k === others.length - 1 ? " dhe " : ", ")}
                  <Link to={`/kompanite/${m.id}`} className="link">
                    {m.name}
                  </Link>
                </span>
              ))}
              {self && (
                <>
                  {" "}
                  te{" "}
                  <Link to={`/institucionet/${g.institution.id}`} className="link">
                    {g.institution.name}
                  </Link>
                </>
              )}
            </p>
            <p className="text-sm text-muted">
              {g.subsector.name} · radhë {g.members.map((m) => m.turns ?? "?").join(" + ")} ·{" "}
              {g.tenders.length} tenderë · <Term t="p" /> = {formatNumber(g.p_adjusted, 3)}
              {g.cover_bids ? ` · ${g.cover_bids} oferta mbuluese` : ""}
            </p>
          </li>
        );
      })}
    </ul>
  );
}

export function RotationList({ pairs, self }: { pairs: RotationPair[]; self?: number }) {
  if (pairs.length === 0)
    return <p className="text-base text-muted">Asnjë çift me rotacion të mundshëm.</p>;
  return (
    <ul className="space-y-2 text-base">
      {pairs.map((p) => {
        const other =
          self === p.company_a.id ? p.company_b : self === p.company_b.id ? p.company_a : null;
        return (
          <li key={p.id} className="border-l-4 border-risk bg-risk-bg px-4 py-2.5">
            {other ? (
              <p>
                me{" "}
                <Link to={`/kompanite/${other.id}`} className="link">
                  {other.name}
                </Link>{" "}
                te{" "}
                <Link
                  to={`/institucionet/${p.institution.id}`}
                  className="link"
                >
                  {p.institution.name}
                </Link>
              </p>
            ) : (
              <p>
                <Link to={`/kompanite/${p.company_a.id}`} className="link">
                  {p.company_a.name}
                </Link>{" "}
                dhe{" "}
                <Link to={`/kompanite/${p.company_b.id}`} className="link">
                  {p.company_b.name}
                </Link>
              </p>
            )}
            <p className="text-sm text-muted">
              {p.subsector.name} · {p.wins_a} + {p.wins_b} fitore · radhitje{" "}
              {formatPercent(p.alternation)} · <Term t="p" /> = {formatNumber(p.p_chance, 3)}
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
    <section>
      <SectionHead title={title} description={description} action={action} as="h3" thin />
      {children}
    </section>
  );
}
