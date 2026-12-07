/** "Si ka ndryshuar" on the institution page, and the leaderboard's sparkline. */
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { formatNumber } from "../lib/format";
import {
  describeJumps,
  formatMetric,
  formatTick,
  greyNote,
  METRICS,
  RULE,
  ruleDetail,
  SCALE_TOP,
  sparkGeometry,
  sparkLabel,
  type InstitutionTrends,
  type Jump,
  type MetricCode,
  type SparkPoint,
  type TrendYear,
  type Unit,
} from "../lib/trends";
import { ColumnChart } from "./charts";
import { Term } from "./Term";
import { SectionHead } from "./ui/Card";
import { SkeletonLines } from "./ui/Spinner";

function note(y: TrendYear, code: MetricCode): string {
  if (y.tenders === 0) return "Pa tenderë";
  if (!y.enough) return "Pak tenderë: nuk krahasohet";
  if (y.jumps.includes(code)) return "I pazakontë";
  return y.usual[code] ? "Brenda së zakonshmes" : "Pa vite të mjaftueshme për krahasim";
}

function MetricChart({
  code,
  title,
  description,
  unit,
  years,
}: {
  code: MetricCode;
  title: string;
  description: string;
  unit: Unit;
  years: TrendYear[];
}) {
  const fmt = (v: number | null | undefined) => formatMetric(unit, v);
  return (
    <section aria-label={title}>
      <h4 className="text-lg font-bold">{title}</h4>
      <p className="mb-4 text-sm text-muted">{description}</p>
      <ColumnChart
        label={`${title} sipas vitit`}
        height="h-36"
        scaleTop={SCALE_TOP[unit]}
        tick={(v) => formatTick(unit, v)}
        format={(v) => fmt(v)}
        markedLabel="vit i pazakontë"
        columns={years.map((y) => {
          const usual = y.usual[code];
          const marked = y.jumps.includes(code);
          return {
            key: y.year,
            label: String(y.year),
            value: y[code] ?? 0,
            muted: !y.enough,
            marked,
            tooltip: (
              <div className="space-y-0.5">
                <p className="font-semibold">{y.year}</p>
                <p>{y[code] === null ? "Pa të dhëna" : fmt(y[code])}</p>
                {code !== "tenders" && <p className="text-muted">{formatNumber(y.tenders)} tenderë</p>}
                {code === "top1_share" && y.top1?.name && <p className="text-muted">{y.top1.name}</p>}
                {y.enough && usual && (
                  <p className="text-muted">
                    Zakonisht {fmt(usual.mean)} · pragu {fmt(usual.threshold)}
                  </p>
                )}
                <p className={marked ? "font-semibold text-risk" : "text-muted"}>
                  {marked && "▲ "}
                  {note(y, code)}
                </p>
              </div>
            ),
          };
        })}
        table={{
          head: ["Viti", title, "Tenderë", "Zakonisht", "Pragu", "Shënim"],
          rows: years.map((y) => {
            const u = y.enough ? y.usual[code] : null;
            return [
              y.year,
              fmt(y[code]),
              formatNumber(y.tenders),
              u ? fmt(u.mean) : "—",
              u ? fmt(u.threshold) : "—",
              note(y, code),
            ];
          }),
        }}
      />
    </section>
  );
}

function Legend({ min }: { min: number }) {
  return (
    <p className="flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted">
      <span className="inline-flex items-center gap-1.5">
        <span className="inline-block size-3 bg-chart" aria-hidden="true" /> {min} tenderë e më shumë
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className="inline-block size-3 bg-risk" aria-hidden="true" />
        <span className="text-risk" aria-hidden="true">
          ▲
        </span>{" "}
        Vit i pazakontë
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className="inline-block size-3 bg-border dark:bg-chart-soft/70" aria-hidden="true" /> Më pak se {min}{" "}
        tenderë: nuk krahasohet
      </span>
    </p>
  );
}

function allJumps(years: TrendYear[]): Jump[] {
  return years.flatMap((y) => y.jumps.map((metric) => ({ year: y.year, metric })));
}

export function TrendSection({ institutionId }: { institutionId: number }) {
  const q = useQuery({
    queryKey: ["institution-trends", institutionId],
    queryFn: () => api<InstitutionTrends>(`/api/institutions/${institutionId}/trends`),
  });
  return (
    <section aria-labelledby="si-ka-ndryshuar">
      <SectionHead
        id="si-ka-ndryshuar"
        title="Si ka ndryshuar"
        as="h3"
        thin
      />
      {q.isError && <p className="text-base text-muted">Trendet nuk u ngarkuan: {q.error.message}</p>}
      {q.isPending && <SkeletonLines />}
      {q.data && <TrendBody t={q.data} />}
    </section>
  );
}

function TrendBody({ t }: { t: InstitutionTrends }) {
  const jumps = allJumps(t.years);
  return (
    <div className="space-y-8">
      {/* The rule on the left, what it found and how to read the charts on the right: the same
          two columns as the charts below, so the intro never leaves half the row empty. */}
      <div className="grid gap-x-12 gap-y-5 lg:grid-cols-2">
        <div className="max-w-measure space-y-2 text-base">
          <p>
            {RULE.lead}{" "}
            <Term t="vit i pazakontë" text={ruleDetail(t.rule)}>
              {RULE.term}
            </Term>{" "}
            {RULE.rest}
          </p>
          <p className="text-sm text-muted">{greyNote(t.rule)} Një shenjë është arsye për të parë më nga afër, jo provë.</p>
        </div>
        <div className="space-y-3 self-start border-t border-border pt-3">
          <p className="text-base font-semibold" data-testid="trend-summary">
            {jumps.length ? (
              <>
                <span className="text-risk" aria-hidden="true">
                  ▲{" "}
                </span>
                Vite të pazakonta: {describeJumps(jumps)}
              </>
            ) : (
              "Asnjë vit i pazakontë."
            )}
          </p>
          <Legend min={t.rule.min_tenders} />
        </div>
      </div>
      <div className="grid gap-x-12 gap-y-10 lg:grid-cols-2">
        {METRICS.map((m) => (
          <MetricChart key={m.code} {...m} years={t.years} />
        ))}
      </div>
    </div>
  );
}

/** Average risk per year in a small line, on the score's fixed 0–100 scale. */
export function Sparkline({ points, width = 112, height = 30 }: { points: SparkPoint[]; width?: number; height?: number }) {
  if (points.length === 0) return null;
  const g = sparkGeometry(points, width, height);
  const label = sparkLabel(points);
  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      role="img"
      aria-label={label}
      className="block shrink-0 overflow-visible"
    >
      <title>{label}</title>
      <line x1={0} x2={width} y1={g.midY} y2={g.midY} className="stroke-border" strokeDasharray="2 3" />
      {g.segments.map((s) =>
        s.includes(" ") ? (
          <polyline
            key={s}
            points={s}
            pathLength={1}
            data-reveal="line"
            fill="none"
            className="stroke-chart"
            strokeWidth={1.5}
            strokeLinejoin="round"
          />
        ) : (
          <circle key={s} cx={s.split(",")[0]} cy={s.split(",")[1]} r={1.6} className="fill-chart" data-reveal="dot" />
        ),
      )}
      {g.dots.map((d) =>
        d.kind === "grey" ? (
          <circle
            key={`g${d.year}`}
            cx={d.x}
            cy={d.y}
            r={1.8}
            className="fill-chart-soft opacity-70"
            data-kind="grey"
            data-reveal="dot"
          />
        ) : (
          <circle
            key={`j${d.year}`}
            cx={d.x}
            cy={d.y}
            r={3}
            className="fill-risk stroke-surface"
            strokeWidth={1.5}
            data-kind="jump"
            data-reveal="dot"
          />
        ),
      )}
    </svg>
  );
}
