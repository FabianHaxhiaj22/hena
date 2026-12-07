import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { FlaskConical, RotateCcw } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router";
import { StatTile } from "../components/charts";
import { Alert } from "../components/ui/Alert";
import { Button } from "../components/ui/Button";
import { PageHeader, SectionHead } from "../components/ui/Card";
import { cx } from "../components/ui/cx";
import { PageLoader } from "../components/ui/Spinner";
import { api, post } from "../lib/api";
import { formatNumber, formatPercent } from "../lib/format";
import {
  changedFrom,
  formatThreshold,
  formatWeight,
  META_PATH,
  moveText,
  RANK_PATH,
  requestBody,
  resetOne,
  sameSettings,
  slopeY,
  useDebounced,
  v2Settings,
  type IndicatorSpec,
  type RankRow,
  type Settings,
  type WhatIfMeta,
  type WhatIfResult,
} from "../lib/whatif";

/** A labelled range input with the v2 value marked under the track. */
function Slider({
  id,
  label,
  value,
  v2,
  min,
  max,
  step,
  format,
  onChange,
}: {
  id: string;
  label: string;
  value: number;
  v2: number;
  min: number;
  max: number;
  step: number;
  format: (v: number) => string;
  onChange: (v: number) => void;
}) {
  const changed = Math.abs(value - v2) > 1e-9;
  const at = max > min ? ((v2 - min) / (max - min)) * 100 : 0;
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <label htmlFor={id} className="text-muted">
          {label}
        </label>
        <span className={cx("whitespace-nowrap", changed ? "font-bold text-text" : "text-muted")}>
          {format(value)}
          {changed && <span className="font-normal text-muted"> (v2: {format(v2)})</span>}
        </span>
      </div>
      <div className="relative">
        <input
          id={id}
          type="range"
          min={min}
          max={max}
          step={step}
          value={value}
          aria-valuetext={format(value)}
          onChange={(e) => onChange(Number(e.target.value))}
          className="w-full accent-text"
        />
        <span
          className="pointer-events-none absolute -bottom-0.5 h-1.5 w-px bg-muted"
          style={{ left: `calc(${at}% + ${(0.5 - at / 100) * 16}px)` }}
          aria-hidden="true"
          title="Vlera e v2"
        />
      </div>
    </div>
  );
}

function IndicatorControl({
  spec,
  settings,
  v2,
  fired,
  onChange,
}: {
  spec: IndicatorSpec;
  settings: Settings;
  v2: Settings;
  fired: number | undefined;
  onChange: (s: Settings) => void;
}) {
  const t = spec.threshold;
  const changed = changedFrom(settings, v2).includes(spec.code);
  const off = settings.weights[spec.code] === 0;
  return (
    <li className={cx("space-y-2 py-4", off && "opacity-70")}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-semibold leading-snug">{spec.label}</p>
          <p className="text-sm text-muted">
            {spec.network && <span className="mr-2 border border-border px-1.5 text-xs">rrjeti</span>}
            {off ? "I fikur" : `Ndizet te ${formatNumber(fired ?? spec.fired_v2)} tenderë`}
            {fired !== undefined && fired !== spec.fired_v2 && ` (v2: ${formatNumber(spec.fired_v2)})`}
          </p>
        </div>
        {changed && (
          <button
            type="button"
            onClick={() => onChange(resetOne(settings, v2, spec.code))}
            className="shrink-0 text-sm text-muted underline hover:text-text"
            aria-label={`Kthe te v2: ${spec.label}`}
          >
            si v2
          </button>
        )}
      </div>
      <Slider
        id={`w-${spec.code}`}
        label="Pesha"
        value={settings.weights[spec.code]!}
        v2={v2.weights[spec.code]!}
        min={0}
        max={1}
        step={0.05}
        format={formatWeight}
        onChange={(v) => onChange({ ...settings, weights: { ...settings.weights, [spec.code]: v } })}
      />
      {t ? (
        <>
          <Slider
            id={`t-${spec.code}`}
            label={`Pragu: ${t.name} ${t.op}`}
            value={settings.thresholds[spec.code]!}
            v2={v2.thresholds[spec.code]!}
            min={t.min}
            max={t.max}
            step={t.step}
            format={(v) => formatThreshold(v, t.unit)}
            onChange={(v) =>
              onChange({ ...settings, thresholds: { ...settings.thresholds, [spec.code]: v } })
            }
          />
          {t.note && <p className="text-xs text-muted">{t.note}</p>}
        </>
      ) : (
        <p className="text-xs text-muted">Pa prag: vlen për llojin e procedurës.</p>
      )}
    </li>
  );
}

const LINE: Record<RankRow["status"], { cls: string; width: number; dash?: string; label: string }> = {
  entered: { cls: "stroke-text", width: 2.25, label: "Hyri në 50 të parët" },
  left: { cls: "stroke-text", width: 2, dash: "5 4", label: "Doli nga 50 të parët" },
  up: { cls: "stroke-chart-soft", width: 1.5, label: "U ngjit" },
  down: { cls: "stroke-chart-soft", width: 1.5, label: "Zbriti" },
  same: { cls: "stroke-chart-soft opacity-50", width: 1, label: "Pa ndryshim" },
};

/** Slope chart: v2 rank on the left, the exploration's rank on the right. */
function RankChart({ result }: { result: WhatIfResult }) {
  const [hover, setHover] = useState<number | null>(null);
  const n = result.top_n;
  const W = 760;
  const H = 380;
  const x0 = 70;
  const x1 = W - 70;
  const rows = [...result.top, ...result.left];
  // Unchanged first, so the moves are drawn on top.
  const order: RankRow["status"][] = ["same", "up", "down", "left", "entered"];
  const drawn = [...rows].sort((a, b) => order.indexOf(a.status) - order.indexOf(b.status));
  const h = rows.find((r) => r.id === hover) ?? null;
  const ticks = [1, 10, 20, 30, 40, 50].filter((t) => t <= n);
  const y = (r: number) => slopeY(r, n, H);
  const counts = {
    entered: result.summary.entered,
    left: result.summary.left,
    up: result.summary.up,
    down: result.summary.down,
    same: result.summary.same,
  };
  return (
    <figure className="space-y-2">
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
        {(Object.keys(LINE) as RankRow["status"][]).map((s) => (
          <li key={s} className="inline-flex items-center gap-1.5">
            <svg width="22" height="8" aria-hidden="true">
              <line
                x1="0"
                y1="4"
                x2="22"
                y2="4"
                className={LINE[s].cls}
                strokeWidth={LINE[s].width}
                strokeDasharray={LINE[s].dash}
              />
            </svg>
            {LINE[s].label} ({formatNumber(counts[s])})
          </li>
        ))}
      </ul>
      <div className="relative max-w-[46rem]">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="h-auto w-full"
          role="img"
          aria-label={`Ndryshimi i renditjes: ${counts.entered} tenderë hynë në ${n} të parët, ${counts.left} dolën, ${counts.up} u ngjitën dhe ${counts.down} zbritën.`}
          onMouseLeave={() => setHover(null)}
        >
          {ticks.map((t) => (
            <g key={t} className="fill-muted text-[15px]">
              <line x1={x0} x2={x1} y1={y(t)} y2={y(t)} className="stroke-track" strokeWidth={1} />
              <text x={x0 - 10} y={y(t)} dy="0.35em" textAnchor="end">
                #{t}
              </text>
              <text x={x1 + 10} y={y(t)} dy="0.35em">
                #{t}
              </text>
            </g>
          ))}
          <g className="fill-muted text-[15px]">
            <text x={x0 - 10} y={y(n + 4)} dy="0.35em" textAnchor="end">
              &gt; {n}
            </text>
            <text x={x1 + 10} y={y(n + 4)} dy="0.35em">
              &gt; {n}
            </text>
          </g>
          {drawn.map((r) => {
            const l = LINE[r.status];
            const active = hover === r.id;
            const dim = hover !== null && !active;
            return (
              <g key={r.id} onMouseEnter={() => setHover(r.id)} onFocus={() => setHover(r.id)}>
                <line
                  x1={x0}
                  y1={y(r.rank_v2)}
                  x2={x1}
                  y2={y(r.rank)}
                  className={active ? "stroke-text" : l.cls}
                  strokeWidth={active ? 3 : l.width}
                  strokeDasharray={l.dash}
                  opacity={dim ? 0.25 : 1}
                  strokeLinecap="round"
                />
                <line
                  x1={x0}
                  y1={y(r.rank_v2)}
                  x2={x1}
                  y2={y(r.rank)}
                  stroke="transparent"
                  strokeWidth={10}
                >
                  <title>{`${r.title ?? r.key}: #${r.rank_v2} → #${r.rank}`}</title>
                </line>
              </g>
            );
          })}
          <line x1={x0} x2={x0} y1={6} y2={H - 6} className="stroke-rule" strokeWidth={1.5} />
          <line x1={x1} x2={x1} y1={6} y2={H - 6} className="stroke-rule" strokeWidth={1.5} />
        </svg>
        <div className="mt-1 flex justify-between text-sm font-semibold">
          <span>Modeli v2 (i ngrirë)</span>
          <span>Eksplorimi</span>
        </div>
        <p className="min-h-[3rem] pt-2 text-sm" aria-live="polite">
          {h ? (
            <>
              <span className="font-semibold">{h.title ?? h.key}</span>
              <span className="text-muted">
                {" "}
                · #{formatNumber(h.rank_v2)} → #{formatNumber(h.rank)} · {moveText(h, n)} · pikët{" "}
                {formatNumber(h.score_v2, 1)} → {formatNumber(h.score, 1)}
              </span>
            </>
          ) : (
            <span className="text-muted">Kaloni miun mbi një vijë për ta parë tenderin.</span>
          )}
        </p>
      </div>
    </figure>
  );
}

function MoveCell({ r, n }: { r: RankRow; n: number }) {
  const t = moveText(r, n);
  return (
    <span
      className={cx(
        "whitespace-nowrap",
        r.status === "entered" || r.status === "left" ? "font-bold" : "",
        r.status === "same" && "text-muted",
      )}
    >
      {t}
    </span>
  );
}

function RankTable({ rows, n, caption }: { rows: RankRow[]; n: number; caption: string }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[40rem] text-left text-base">
        <caption className="sr-only">{caption}</caption>
        <thead className="border-b-2 border-rule text-sm text-muted">
          <tr>
            <th className="py-2.5 pr-4 font-semibold whitespace-nowrap">Renditja provë</th>
            <th className="py-2.5 pr-4 font-semibold whitespace-nowrap">Në v2</th>
            <th className="py-2.5 pr-4 font-semibold whitespace-nowrap">Lëvizja</th>
            <th className="py-2.5 pr-4 font-semibold whitespace-nowrap">Tenderi</th>
            <th className="py-2.5 pr-4 text-right font-semibold">Pikët v2 → provë</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {rows.map((r) => (
            <tr key={r.id}>
              <td className="py-2.5 pr-4 font-bold">#{formatNumber(r.rank)}</td>
              <td className="py-2.5 pr-4 text-muted">#{formatNumber(r.rank_v2)}</td>
              <td className="py-2.5 pr-4">
                <MoveCell r={r} n={n} />
              </td>
              <td className="py-2.5 pr-4">
                <Link to={`/tenderet/${r.id}`} className="font-semibold hover:underline">
                  {r.title ?? r.key}
                </Link>
                <span className="block text-sm text-muted">
                  {r.key}
                  {r.subsector ? ` · ${r.subsector}` : ""}
                </span>
              </td>
              <td className="py-2.5 pr-4 text-right whitespace-nowrap">
                <span className="text-muted">{formatNumber(r.score_v2, 1)}</span> →{" "}
                <span className="font-semibold">{formatNumber(r.score, 1)}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Results({ result, fetching }: { result: WhatIfResult; fetching: boolean }) {
  const s = result.summary;
  const n = result.top_n;
  return (
    <div className={cx("space-y-6 transition-opacity", fetching && "opacity-80")}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-xl font-extrabold tracking-tight">
          {result.is_v2 ? "Njësoj si modeli v2" : `${n} të parët në renditjen provë`}
        </h2>
        <span className="inline-flex items-center gap-1.5 border border-rule px-2 py-0.5 text-xs font-bold tracking-wide uppercase">
          <FlaskConical className="size-3.5" aria-hidden="true" /> Eksplorim, nuk ruhet
        </span>
      </div>
      <div className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-4">
        <StatTile label={`Hynë në ${n} të parët`} value={formatNumber(s.entered)} />
        <StatTile label={`Dolën nga ${n} të parët`} value={formatNumber(s.left)} />
        <StatTile
          label="Lëvizën brenda tyre"
          value={formatNumber(s.up + s.down)}
          hint={`${formatNumber(s.up)} lart, ${formatNumber(s.down)} poshtë`}
        />
        <StatTile
          label="Ngjashmëria me v2"
          value={formatNumber(s.spearman, 2)}
          hint="Spearman, e gjithë renditja"
        />
      </div>
      <p className="text-sm text-muted">
        Rrezik i lartë (≥ 90): {formatNumber(s.high)} tenderë (v2: {formatNumber(s.high_v2)});{" "}
        {formatNumber(s.high_entered)} hynë, {formatNumber(s.high_left)} dolën. Pikët ndryshuan te{" "}
        {formatNumber(s.scores_changed)} nga {formatNumber(result.n_tenders)} tenderë (
        {formatPercent(s.scores_changed / Math.max(1, result.n_tenders))}).
      </p>
      <RankChart result={result} />
    </div>
  );
}

export function WhatIfPage() {
  const meta = useQuery({ queryKey: ["whatif", "meta"], queryFn: () => api<WhatIfMeta>(META_PATH) });
  const v2 = useMemo(() => (meta.data ? v2Settings(meta.data) : null), [meta.data]);
  const [edited, setEdited] = useState<Settings | null>(null);
  const settings = edited ?? v2;
  const debounced = useDebounced(settings, 120);
  const rank = useQuery({
    queryKey: ["whatif", "rank", debounced],
    queryFn: () => post<WhatIfResult>(RANK_PATH, requestBody(debounced!)),
    enabled: debounced !== null,
    placeholderData: keepPreviousData,
    staleTime: Infinity,
  });

  if (meta.isPending) return <PageLoader />;
  if (meta.isError) return <Alert tone="danger">{meta.error.message}</Alert>;
  const m = meta.data;
  if (!v2 || !settings) return null;
  const isV2 = sameSettings(settings, v2);
  const changed = changedFrom(settings, v2);
  const preset = m.presets.find((p) => sameSettings(settings, p));
  const reset = () => setEdited(null);
  const result = rank.data;

  return (
    <div className="space-y-8">
      <PageHeader
        kicker={
          <span className="inline-flex items-center gap-1.5">
            <FlaskConical className="size-4" aria-hidden="true" /> Eksplorim · nuk ndryshon modelin
          </span>
        }
        title="Eksploro modelin"
      >
        Çfarë ndodh me renditjen nëse një tregues peshon më shumë, një prag bëhet më i rreptë ose
        Isolation Forest hiqet? Lëvizni rrëshqitësit dhe shikoni cilët tenderë hyjnë ose dalin nga{" "}
        {m.top_n} të parët.
      </PageHeader>

      <p className="-mt-6 text-sm text-muted" data-testid="previous-model-note">
        Kjo faqe eksploron modelin e mëparshëm, v2. Faqet e tjera tregojnë modelin v3.
      </p>

      <Alert tone="warning" title="Kjo është një renditje provë, jo rezultati i modelit">
        <p className="max-w-measure">
          {m.notice} Faqet e tjera, eksporti CSV dhe dosjet PDF tregojnë modelin e aplikacionit (v3).
          Pyjet (Isolation Forest) nuk stërviten përsëri: llogaritja përdor vlerat e ruajtura të
          treguesve, prandaj përgjigjet menjëherë.
        </p>
      </Alert>

      <div
        className="sticky top-16 z-20 -mx-2 flex items-center justify-between gap-x-4 border-b border-rule bg-bg px-2 py-2"
        role="status"
      >
        <p className="flex min-w-0 flex-wrap items-center gap-x-2 text-sm">
          <FlaskConical className="size-4 shrink-0" aria-hidden="true" />
          <span className="font-bold">Eksplorim, nuk ruhet.</span>
          <span className="hidden text-muted sm:inline">
            {isV2
              ? "Cilësimet janë ato të modelit v2."
              : `${changed.length === 1 ? "1 ndryshim" : `${changed.length} ndryshime`} nga v2${preset ? ` (${preset.label})` : ""}.`}
          </span>
          {result && !result.is_v2 && (
            <span className="text-muted">
              {result.top_n} të parët: {formatNumber(result.summary.entered)} hynë,{" "}
              {formatNumber(result.summary.left)} dolën.
            </span>
          )}
          {rank.isFetching && <span className="text-muted">Duke llogaritur…</span>}
        </p>
        <Button variant="secondary" size="sm" onClick={reset} disabled={isV2} className="shrink-0">
          <RotateCcw className="size-4" aria-hidden="true" /> Kthehu te v2
        </Button>
      </div>

      <section aria-labelledby="shabllonet" className="space-y-3">
        <h2 id="shabllonet" className="text-lg font-bold">
          Krahasim i shpejtë
        </h2>
        <div className="grid gap-3 sm:grid-cols-3">
          {m.presets.map((p) => {
            const on = preset?.code === p.code;
            return (
              <button
                key={p.code}
                type="button"
                aria-pressed={on}
                onClick={() =>
                  setEdited(
                    p.code === "v2"
                      ? null
                      : { weights: { ...p.weights }, thresholds: { ...p.thresholds }, anomaly_weight: p.anomaly_weight },
                  )
                }
                className={cx(
                  "border px-4 py-3 text-left transition-colors",
                  on ? "border-rule bg-surface-2 shadow-[inset_0_-3px_0_var(--c-rule)]" : "border-border bg-surface hover:bg-surface-2",
                )}
              >
                <span className="block font-bold">{p.label}</span>
                <span className="mt-0.5 block text-sm text-muted">{p.description}</span>
              </button>
            );
          })}
        </div>
      </section>

      <div className="grid gap-10 lg:grid-cols-[minmax(0,25rem)_minmax(0,1fr)]">
        <section aria-labelledby="rregullimet">
          <SectionHead id="rregullimet" title="Peshat dhe pragjet" as="h3" thin />
          <div className="space-y-2 border-b border-border pb-4">
            <Slider
              id="w-anomaly"
              label="Pesha e Isolation Forest"
              value={settings.anomaly_weight}
              v2={v2.anomaly_weight}
              min={0}
              max={1}
              step={0.05}
              format={formatWeight}
              onChange={(v) => setEdited({ ...settings, anomaly_weight: v })}
            />
            <p className="text-xs text-muted">
              Rezultati = {formatPercent(1 - settings.anomaly_weight)} rregullat +{" "}
              {formatPercent(settings.anomaly_weight)} Isolation Forest (vlera e ruajtur, pa
              stërvitje të re).
            </p>
          </div>
          <ul className="divide-y divide-border">
            {m.indicators.map((spec) => (
              <IndicatorControl
                key={spec.code}
                spec={spec}
                settings={settings}
                v2={v2}
                fired={result?.fired[spec.code]}
                onChange={setEdited}
              />
            ))}
          </ul>
        </section>

        <section aria-label="Rezultati i eksplorimit" className="lg:sticky lg:top-32 lg:max-h-[calc(100vh-9rem)] lg:self-start lg:overflow-y-auto">
          {rank.isError && <Alert tone="danger">{rank.error.message}</Alert>}
          {!result && rank.isPending && <PageLoader />}
          {result && <Results result={result} fetching={rank.isFetching} />}
        </section>
      </div>

      {result && (
        <>
          <section aria-labelledby="hyne-dolen">
            <SectionHead
              id="hyne-dolen"
              title="Kush hyri, kush doli"
              description={`Tenderët që hynë në ${result.top_n} të parët ose dolën prej tyre, dhe sa larg lëvizën.`}
            />
            {result.summary.entered === 0 && result.left.length === 0 ? (
              <p className="text-base text-muted">
                Asnjë tender nuk hyri dhe asnjë nuk doli nga {result.top_n} të parët.
              </p>
            ) : (
              <div className="grid gap-10 xl:grid-cols-2">
                <div>
                  <h3 className="mb-2 text-lg font-bold">Hynë ({formatNumber(result.summary.entered)})</h3>
                  <RankTable
                    rows={result.top.filter((r) => r.status === "entered")}
                    n={result.top_n}
                    caption="Tenderët që hynë"
                  />
                </div>
                <div>
                  <h3 className="mb-2 text-lg font-bold">Dolën ({formatNumber(result.left.length)})</h3>
                  <RankTable rows={result.left} n={result.top_n} caption="Tenderët që dolën" />
                </div>
              </div>
            )}
          </section>
          <section aria-labelledby="renditja">
            <SectionHead
              id="renditja"
              title={`${result.top_n} të parët, renditja provë`}
              description="Renditja sipas pikëve provë; kur pikët janë të barabarta, sipas kodit të tenderit, si në listën e tenderëve."
            />
            <RankTable rows={result.top} n={result.top_n} caption="Renditja provë" />
          </section>
          <p className="text-sm text-muted">
            Llogaritur nga vlerat e ruajtura të modelit {result.base_version}. Për mënyrën si llogaritet,
            shih <Link to="/metodologjia" className="link">Metodologjinë</Link>.
          </p>
        </>
      )}
    </div>
  );
}
