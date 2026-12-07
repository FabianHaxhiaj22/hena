import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { FlaskConical, RotateCcw } from "lucide-react";
import { useLayoutEffect, useMemo, useState, type CSSProperties } from "react";
import { Link, useSearchParams } from "react-router";
import { StatTile } from "../components/charts";
import { Alert, Note } from "../components/ui/Alert";
import { Button } from "../components/ui/Button";
import { PageHeader, SectionHead } from "../components/ui/Card";
import { cx } from "../components/ui/cx";
import { PageLoader } from "../components/ui/Spinner";
import { api, post } from "../lib/api";
import { formatNumber, formatPercent } from "../lib/format";
import { FAMILY_NAMES } from "../lib/method";
import {
  changedFrom,
  DEFAULT_WHATIF_MODEL,
  formatBalance,
  formatCorroboration,
  formatThreshold,
  formatWeight,
  frozenSettings,
  metaPath,
  moveText,
  presetSettings,
  RANK_PATH,
  requestBody,
  resetOne,
  sameSettings,
  slopeY,
  useDebounced,
  whatIfModelOf,
  WHATIF_MODELS,
  type IndicatorSpec,
  type RankRow,
  type Settings,
  type WhatIfMeta,
  type WhatIfModel,
  type WhatIfResult,
} from "../lib/whatif";

const MODEL_NOTE: Record<WhatIfModel, string> = {
  v3: "modeli i aplikacionit",
  v2: "modeli i mëparshëm",
};

/** A labelled range input with the frozen model's value marked under the track. */
function Slider({
  id,
  label,
  value,
  frozen,
  model,
  min,
  max,
  step,
  format,
  onChange,
}: {
  id: string;
  label: string;
  value: number;
  frozen: number;
  model: WhatIfModel;
  min: number;
  max: number;
  step: number;
  format: (v: number) => string;
  onChange: (v: number) => void;
}) {
  const changed = Math.abs(value - frozen) > 1e-9;
  const at = max > min ? ((frozen - min) / (max - min)) * 100 : 0;
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3 text-sm">
        <label htmlFor={id} className="text-muted">
          {label}
        </label>
        <span className={cx("whitespace-nowrap", changed ? "font-bold text-text" : "text-muted")}>
          {format(value)}
          {changed && (
            <span className="font-normal text-muted">
              {" "}
              ({model}: {format(frozen)})
            </span>
          )}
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
          title={`Vlera e ${model}`}
        />
      </div>
    </div>
  );
}

function ResetLink({ model, label, onClick }: { model: WhatIfModel; label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="shrink-0 text-sm text-muted underline hover:text-text"
      aria-label={`Kthe te ${model}: ${label}`}
    >
      si {model}
    </button>
  );
}

function IndicatorControl({
  spec,
  settings,
  frozen,
  model,
  fired,
  onChange,
}: {
  spec: IndicatorSpec;
  settings: Settings;
  frozen: Settings;
  model: WhatIfModel;
  fired: number | undefined;
  onChange: (s: Settings) => void;
}) {
  const t = spec.threshold;
  const changed = changedFrom(settings, frozen).includes(spec.code);
  const off = settings.weights[spec.code] === 0;
  return (
    <li className={cx("space-y-2 py-4", off && "opacity-70")}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-semibold leading-snug">{spec.label}</p>
          <p className="text-sm text-muted">
            {spec.family && (
              <span className="mr-2 border border-border px-1.5 text-xs" title="Familja e provave">
                {FAMILY_NAMES[spec.family] ?? spec.family}
              </span>
            )}
            {spec.network && <span className="mr-2 border border-border px-1.5 text-xs">rrjeti</span>}
            {off ? "I fikur" : `Ndizet te ${formatNumber(fired ?? spec.fired_frozen)} tenderë`}
            {fired !== undefined && fired !== spec.fired_frozen && ` (${model}: ${formatNumber(spec.fired_frozen)})`}
          </p>
        </div>
        {changed && (
          <ResetLink model={model} label={spec.label} onClick={() => onChange(resetOne(settings, frozen, spec.code))} />
        )}
      </div>
      <Slider
        id={`w-${spec.code}`}
        label="Pesha"
        value={settings.weights[spec.code]!}
        frozen={frozen.weights[spec.code]!}
        model={model}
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
            frozen={frozen.thresholds[spec.code]!}
            model={model}
            min={t.min}
            max={t.max}
            step={t.step}
            format={(v) => formatThreshold(v, t.unit, t.step)}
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

/**
 * The rendered size of an element, kept up to date. Returns a callback ref, so the element is
 * observed whenever it appears (the sticky bar only renders once the model's settings load).
 * 0 until measured (and in tests, where there is no ResizeObserver), so callers keep a default.
 */
function useSize<T extends HTMLElement>() {
  const [el, setEl] = useState<T | null>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  useLayoutEffect(() => {
    if (!el || typeof ResizeObserver === "undefined") return;
    const read = () => {
      const r = el.getBoundingClientRect();
      const next = { width: Math.round(r.width), height: Math.round(r.height) };
      setSize((s) => (s.width === next.width && s.height === next.height ? s : next));
    };
    read();
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, [el]);
  return [setEl, size] as const;
}

const LINE: Record<RankRow["status"], { cls: string; width: number; dash?: string; label: string }> = {
  entered: { cls: "stroke-text", width: 2.25, label: "Hyri në 50 të parët" },
  left: { cls: "stroke-text", width: 2, dash: "5 4", label: "Doli nga 50 të parët" },
  up: { cls: "stroke-chart-soft", width: 1.5, label: "U ngjit" },
  down: { cls: "stroke-chart-soft", width: 1.5, label: "Zbriti" },
  same: { cls: "stroke-chart-soft opacity-50", width: 1, label: "Pa ndryshim" },
};

/**
 * Slope chart: the frozen model's rank on the left, the exploration's rank on the right. It is
 * drawn at the width of its panel (one SVG unit = one pixel), so it fills the panel on a wide
 * screen without growing taller, and its labels keep their size.
 */
function RankChart({ result }: { result: WhatIfResult }) {
  const [hover, setHover] = useState<number | null>(null);
  const [box, size] = useSize<HTMLDivElement>();
  const n = result.top_n;
  const W = Math.max(size.width || 760, 280);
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
      <div ref={box} className="relative" data-testid="rank-chart">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="block h-auto w-full"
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
                  y1={y(r.rank_frozen)}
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
                  y1={y(r.rank_frozen)}
                  x2={x1}
                  y2={y(r.rank)}
                  stroke="transparent"
                  strokeWidth={10}
                >
                  <title>{`${r.title ?? r.key}: #${r.rank_frozen} → #${r.rank}`}</title>
                </line>
              </g>
            );
          })}
          <line x1={x0} x2={x0} y1={6} y2={H - 6} className="stroke-rule" strokeWidth={1.5} />
          <line x1={x1} x2={x1} y1={6} y2={H - 6} className="stroke-rule" strokeWidth={1.5} />
        </svg>
        <div className="mt-1 flex justify-between text-sm font-semibold">
          <span>Modeli {result.model} (i ngrirë)</span>
          <span>Eksplorimi</span>
        </div>
        <p className="min-h-[3rem] pt-2 text-sm" aria-live="polite">
          {h ? (
            <>
              <span className="font-semibold">{h.title ?? h.key}</span>
              <span className="text-muted">
                {" "}
                · #{formatNumber(h.rank_frozen)} → #{formatNumber(h.rank)} · {moveText(h, n)} · pikët{" "}
                {formatNumber(h.score_frozen, 1)} → {formatNumber(h.score, 1)}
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

function RankTable({
  rows,
  n,
  caption,
  model,
}: {
  rows: RankRow[];
  n: number;
  caption: string;
  model: WhatIfModel;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[40rem] text-left text-base">
        <caption className="sr-only">{caption}</caption>
        <thead className="border-b-2 border-rule text-sm text-muted">
          <tr>
            <th className="py-2.5 pr-4 font-semibold whitespace-nowrap">Renditja provë</th>
            <th className="py-2.5 pr-4 font-semibold whitespace-nowrap">Në {model}</th>
            <th className="py-2.5 pr-4 font-semibold whitespace-nowrap">Lëvizja</th>
            <th className="py-2.5 pr-4 font-semibold whitespace-nowrap">Tenderi</th>
            <th className="py-2.5 pr-4 text-right font-semibold">Pikët {model} → provë</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {rows.map((r) => (
            <tr key={r.id}>
              <td className="py-2.5 pr-4 font-bold">#{formatNumber(r.rank)}</td>
              <td className="py-2.5 pr-4 text-muted">#{formatNumber(r.rank_frozen)}</td>
              <td className="py-2.5 pr-4">
                <MoveCell r={r} n={n} />
              </td>
              <td className="py-2.5 pr-4">
                <Link to={`/tenderet/${r.id}`} className="font-semibold link-slide">
                  {r.title ?? r.key}
                </Link>
                <span className="block text-sm text-muted">
                  {r.key}
                  {r.subsector ? ` · ${r.subsector}` : ""}
                </span>
              </td>
              <td className="py-2.5 pr-4 text-right whitespace-nowrap">
                <span className="text-muted">{formatNumber(r.score_frozen, 1)}</span> →{" "}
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
          {result.is_frozen ? `Njësoj si modeli ${result.model}` : `${n} të parët në renditjen provë`}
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
          label={`Ngjashmëria me ${result.model}`}
          value={formatNumber(s.spearman, 2)}
          hint="Spearman, e gjithë renditja"
        />
      </div>
      <p className="text-sm text-muted">
        Rrezik i lartë (≥ 90): {formatNumber(s.high)} tenderë ({result.model}: {formatNumber(s.high_frozen)});{" "}
        {formatNumber(s.high_entered)} hynë, {formatNumber(s.high_left)} dolën. Pikët ndryshuan te{" "}
        {formatNumber(s.scores_changed)} nga {formatNumber(result.n_tenders)} tenderë (
        {formatPercent(s.scores_changed / Math.max(1, result.n_tenders))}).
      </p>
      <RankChart result={result} />
    </div>
  );
}

/** v3 / v2: which frozen model the page explores. Kept in the URL (?model=v2). */
function ModelSwitch({ model }: { model: WhatIfModel }) {
  const [sp, setSp] = useSearchParams();
  const choose = (m: WhatIfModel) => {
    const next = new URLSearchParams(sp);
    if (m === DEFAULT_WHATIF_MODEL) next.delete("model");
    else next.set("model", m);
    setSp(next);
  };
  return (
    <fieldset className="flex flex-wrap items-center gap-x-3 gap-y-2">
      <legend className="sr-only">Modeli që eksplorohet</legend>
      <span className="text-sm font-semibold text-muted" aria-hidden="true">
        Modeli
      </span>
      <div className="inline-flex border border-rule">
        {WHATIF_MODELS.map((m, k) => (
          <label
            key={m}
            title={MODEL_NOTE[m]}
            className={cx(
              "relative flex h-9 cursor-pointer items-center px-3 text-sm transition-colors duration-200",
              "has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2",
              k > 0 && "border-l border-rule",
              model === m ? "bg-primary text-primary-fg" : "bg-surface hover:bg-surface-2",
            )}
          >
            <input
              type="radio"
              name="whatif-model"
              value={m}
              checked={model === m}
              onChange={() => choose(m)}
              aria-label={`Modeli ${m} · ${MODEL_NOTE[m]}`}
              className="sr-only"
            />
            <span className="font-bold" aria-hidden="true">
              Modeli {m}
            </span>
          </label>
        ))}
      </div>
      {model !== DEFAULT_WHATIF_MODEL && (
        <Note tip="Faqet e tjera, eksporti CSV dhe dosjet PDF tregojnë modelin e aplikacionit (v3).">
          Eksploron modelin e mëparshëm, v2.
        </Note>
      )}
    </fieldset>
  );
}

/** v3 only: how the families of evidence and the two ranks are combined. */
function CombineControls({
  meta,
  settings,
  frozen,
  onChange,
}: {
  meta: WhatIfMeta;
  settings: Settings;
  frozen: Settings;
  onChange: (s: Settings) => void;
}) {
  const c = meta.corroboration;
  const o = meta.overall_weight;
  if (!c || !o || settings.corroboration === undefined || settings.overall_weight === undefined) return null;
  const changed = changedFrom(settings, frozen);
  return (
    <div className="space-y-4 border-b border-border py-4">
      <div className="space-y-2">
        <div className="flex items-start justify-between gap-3">
          <p className="font-semibold leading-snug">Prova nga një familje tjetër</p>
          {changed.includes("corroboration") && (
            <ResetLink
              model={meta.model}
              label="Prova nga një familje tjetër"
              onClick={() => onChange(resetOne(settings, frozen, "corroboration"))}
            />
          )}
        </div>
        <Slider
          id="corroboration"
          label="Sa vlen çdo familje pas më të fortës"
          value={settings.corroboration}
          frozen={frozen.corroboration!}
          model={meta.model}
          min={c.min}
          max={c.max}
          step={c.step}
          format={formatCorroboration}
          onChange={(v) => onChange({ ...settings, corroboration: v })}
        />
        <p className="text-xs text-muted">
          Një mekanizëm i dytë i pavarur (p.sh. konkurrenca dhe copëzimi) vlen ×2 te v3. Me ×1 provat thjesht mblidhen,
          si te v2. Konteksti i blerësit nuk përforcon kurrë.
        </p>
      </div>
      <div className="space-y-2">
        <div className="flex items-start justify-between gap-3">
          <p className="font-semibold leading-snug">Renditja e përgjithshme dhe nënsektori</p>
          {changed.includes("overall") && (
            <ResetLink
              model={meta.model}
              label="Renditja e përgjithshme dhe nënsektori"
              onClick={() => onChange(resetOne(settings, frozen, "overall"))}
            />
          )}
        </div>
        <Slider
          id="overall"
          label="E përgjithshme / brenda nënsektorit"
          value={settings.overall_weight}
          frozen={frozen.overall_weight!}
          model={meta.model}
          min={o.min}
          max={o.max}
          step={o.step}
          format={formatBalance}
          onChange={(v) => onChange({ ...settings, overall_weight: v })}
        />
        <p className="text-xs text-muted">
          0% = tenderi krahasohet vetëm me nënsektorin e vet, si te v2. 100% = vetëm me gjithë listën.
        </p>
      </div>
    </div>
  );
}

function Explorer({ model }: { model: WhatIfModel }) {
  const meta = useQuery({ queryKey: ["whatif", "meta", model], queryFn: () => api<WhatIfMeta>(metaPath(model)) });
  const frozen = useMemo(() => (meta.data ? frozenSettings(meta.data) : null), [meta.data]);
  const [edited, setEdited] = useState<Settings | null>(null);
  const [barRef, bar] = useSize<HTMLDivElement>();
  const settings = edited ?? frozen;
  const debounced = useDebounced(settings, 120);
  const rank = useQuery({
    queryKey: ["whatif", "rank", model, debounced],
    queryFn: () => post<WhatIfResult>(RANK_PATH, requestBody(debounced!, model)),
    enabled: debounced !== null && !!meta.data?.base_version,
    placeholderData: keepPreviousData,
    staleTime: Infinity,
  });

  if (meta.isPending) return <PageLoader />;
  if (meta.isError) return <Alert tone="danger">{meta.error.message}</Alert>;
  const m = meta.data;
  if (!frozen || !settings) return null;
  if (!m.base_version) return <Alert tone="info">Modeli {model} nuk është llogaritur ende.</Alert>;
  const isFrozen = sameSettings(settings, frozen);
  const changed = changedFrom(settings, frozen);
  const preset = m.presets.find((p) => sameSettings(settings, presetSettings(p)));
  const reset = () => setEdited(null);
  const result = rank.data;
  // The results panel sticks below the header (4rem) and this bar, with 1rem of air. The bar can
  // wrap to two lines, so its height is measured rather than assumed.
  const stick = { "--wi-bar": `${bar.height || 56}px` } as CSSProperties;

  return (
    <>
      <div
        ref={barRef}
        className="sticky top-16 z-20 -mx-2 flex items-center justify-between gap-x-4 border-b border-rule bg-bg px-2 py-2"
        role="status"
      >
        <p className="flex min-w-0 flex-wrap items-center gap-x-2 text-sm">
          <FlaskConical className="size-4 shrink-0" aria-hidden="true" />
          <span className="font-bold">Eksplorim, nuk ruhet.</span>
          <span className="hidden text-muted sm:inline">
            {isFrozen
              ? `Cilësimet janë ato të modelit ${model}.`
              : `${changed.length === 1 ? "1 ndryshim" : `${changed.length} ndryshime`} nga ${model}${preset ? ` (${preset.label})` : ""}.`}
          </span>
          {result && !result.is_frozen && (
            <span className="text-muted">
              {result.top_n} të parët: {formatNumber(result.summary.entered)} hynë,{" "}
              {formatNumber(result.summary.left)} dolën.
            </span>
          )}
          {rank.isFetching && <span className="text-muted">Duke llogaritur…</span>}
        </p>
        <Button variant="secondary" size="sm" onClick={reset} disabled={isFrozen} className="shrink-0">
          <RotateCcw className="size-4" aria-hidden="true" /> Kthehu te {model}
        </Button>
      </div>

      <section aria-labelledby="shabllonet" className="space-y-3">
        <h2 id="shabllonet" className="text-lg font-bold">
          Krahasim i shpejtë
        </h2>
        <div className={cx("grid gap-3 sm:grid-cols-2", m.presets.length === 4 ? "xl:grid-cols-4" : "lg:grid-cols-3")}>
          {m.presets.map((p) => {
            const on = preset?.code === p.code;
            return (
              <button
                key={p.code}
                type="button"
                aria-pressed={on}
                onClick={() => setEdited(p.code === model ? null : presetSettings(p))}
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
              frozen={frozen.anomaly_weight}
              model={model}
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
          <CombineControls meta={m} settings={settings} frozen={frozen} onChange={setEdited} />
          <ul className="divide-y divide-border">
            {m.indicators.map((spec) => (
              <IndicatorControl
                key={spec.code}
                spec={spec}
                settings={settings}
                frozen={frozen}
                model={model}
                fired={result?.fired[spec.code]}
                onChange={setEdited}
              />
            ))}
          </ul>
        </section>

        <section
          aria-label="Rezultati i eksplorimit"
          data-testid="whatif-results"
          style={stick}
          className="lg:sticky lg:top-[calc(5rem+var(--wi-bar))] lg:max-h-[calc(100vh-6rem-var(--wi-bar))] lg:self-start lg:overflow-y-auto"
        >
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
                    model={result.model}
                  />
                </div>
                <div>
                  <h3 className="mb-2 text-lg font-bold">Dolën ({formatNumber(result.left.length)})</h3>
                  <RankTable rows={result.left} n={result.top_n} caption="Tenderët që dolën" model={result.model} />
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
            <RankTable rows={result.top} n={result.top_n} caption="Renditja provë" model={result.model} />
          </section>
          <p className="text-sm text-muted">
            Llogaritur nga vlerat e ruajtura të modelit {result.base_version}. Për mënyrën si llogaritet,
            shih <Link to="/metodologjia" className="link">Metodologjinë</Link>.
          </p>
        </>
      )}
    </>
  );
}

export function WhatIfPage() {
  const [sp] = useSearchParams();
  const model = whatIfModelOf(sp);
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
        Lëvizni rrëshqitësit dhe shikoni cilët tenderë hyjnë ose dalin nga 50 të parët.
      </PageHeader>

      <div className="-mt-4 space-y-3">
        <ModelSwitch model={model} />
        <div data-testid="exploration-note">
          <Note
            tip={
              <>
                Pikët e modelit {model} (i ngrirë) nuk ndryshojnë dhe asgjë nuk ruhet. Pyjet (Isolation Forest) nuk
                stërviten përsëri: llogaritja përdor vlerat e ruajtura të treguesve.
              </>
            }
          >
            Kjo është një renditje provë, jo rezultati i modelit.
          </Note>
        </div>
      </div>

      <Explorer key={model} model={model} />
    </div>
  );
}
