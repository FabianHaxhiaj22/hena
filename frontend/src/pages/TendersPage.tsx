import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight, Download, Search, X } from "lucide-react";
import { useId, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";
import { TenderTable } from "../components/TenderTable";
import { Alert, EmptyState } from "../components/ui/Alert";
import { Button } from "../components/ui/Button";
import { PageHeader } from "../components/ui/Card";
import { cx } from "../components/ui/cx";
import { Input, Select } from "../components/ui/Field";
import { PageLoader, Spinner } from "../components/ui/Spinner";
import { api } from "../lib/api";
import { formatNumber } from "../lib/format";
import {
  countActive,
  DEFAULT_MODEL,
  exportPath,
  FLAG_GROUP_LABELS,
  FLAG_SHORT,
  LEVELS,
  modelOf,
  searchApiPath,
  SORTS,
  type CompanyProfile,
  type InstitutionRow,
  type ModelCode,
  type RiskMeta,
  type SearchResult,
} from "../lib/platform";

const PAGE_SIZE = 25;
const TEXT_KEYS = ["q", "date_from", "date_to", "value_min", "value_max"] as const;
type TextKey = (typeof TEXT_KEYS)[number];

function CheckGroup({
  legend,
  name,
  options,
  selected,
  onToggle,
}: {
  legend: string;
  name: string;
  options: { code: string; label: string; title?: string }[];
  selected: string[];
  onToggle: (name: string, code: string) => void;
}) {
  return (
    <fieldset className="space-y-2 border-t border-border pt-3">
      <legend className="mb-1 text-sm font-bold">{legend}</legend>
      {options.map((o) => (
        <label key={o.code} className="flex cursor-pointer items-start gap-2.5 text-base" title={o.title}>
          <input
            type="checkbox"
            className="mt-1 size-4 shrink-0 accent-[var(--c-text)]"
            checked={selected.includes(o.code)}
            onChange={() => onToggle(name, o.code)}
          />
          <span>{o.label}</span>
        </label>
      ))}
    </fieldset>
  );
}

function Filters({ meta }: { meta: RiskMeta }) {
  const [sp, setSp] = useSearchParams();
  const institutions = useQuery({
    queryKey: ["institutions", "name"],
    queryFn: () => api<{ items: InstitutionRow[] }>("/api/institutions?sort=name"),
    staleTime: 5 * 60_000,
  });
  const companyId = sp.get("company");
  const company = useQuery({
    queryKey: ["company", companyId],
    queryFn: () => api<CompanyProfile>(`/api/companies/${companyId}`),
    enabled: !!companyId,
    staleTime: 5 * 60_000,
  });

  const fromUrl = () =>
    Object.fromEntries(TEXT_KEYS.map((k) => [k, sp.get(k) ?? ""])) as Record<TextKey, string>;
  const [draft, setDraft] = useState(fromUrl);
  // Back/forward or a link changes the URL: show its values in the inputs.
  const spKey = sp.toString();
  const [synced, setSynced] = useState(spKey);
  if (synced !== spKey) {
    setSynced(spKey);
    setDraft(fromUrl());
  }
  const uid = useId();

  const update = (fn: (p: URLSearchParams) => void) => {
    const next = new URLSearchParams(sp);
    fn(next);
    next.delete("page");
    setSp(next);
  };
  const toggle = (name: string, code: string) =>
    update((p) => {
      const cur = p.getAll(name);
      p.delete(name);
      const next = cur.includes(code) ? cur.filter((c) => c !== code) : [...cur, code];
      next.forEach((c) => p.append(name, c));
    });
  const setOne = (name: string, value: string) =>
    update((p) => (value ? p.set(name, value) : p.delete(name)));
  const submit = (e: FormEvent) => {
    e.preventDefault();
    update((p) => {
      for (const k of TEXT_KEYS) {
        const v = draft[k].trim();
        if (v) p.set(k, v);
        else p.delete(k);
      }
    });
  };
  const field = (k: TextKey) => ({
    value: draft[k],
    onChange: (e: React.ChangeEvent<HTMLInputElement>) => setDraft({ ...draft, [k]: e.target.value }),
  });
  const groups = Object.keys(FLAG_GROUP_LABELS);

  return (
    <form onSubmit={submit} className="space-y-5" aria-label="Filtrat">
      <div className="space-y-1.5">
        <label htmlFor={`${uid}-q`} className="text-sm font-bold">
          Kërko në titull ose kod
        </label>
        <div className="flex gap-2">
          <Input id={`${uid}-q`} placeholder="p.sh. reagent, SIN-T-000123" {...field("q")} />
          <Button type="submit" variant="secondary" aria-label="Kërko">
            <Search className="size-4" aria-hidden="true" />
          </Button>
        </div>
      </div>

      <fieldset className="grid grid-cols-2 gap-2">
        <legend className="mb-1 text-sm font-bold">Data e shpalljes</legend>
        <Input type="date" aria-label="Nga data" min="2013-01-01" max="2025-12-31" {...field("date_from")} />
        <Input type="date" aria-label="Deri më" min="2013-01-01" max="2025-12-31" {...field("date_to")} />
      </fieldset>

      <fieldset className="grid grid-cols-2 gap-2">
        <legend className="mb-1 text-sm font-bold">Oferta fituese (lekë)</legend>
        <Input type="number" min={0} step={1000} placeholder="nga" aria-label="Vlera minimale" {...field("value_min")} />
        <Input type="number" min={0} step={1000} placeholder="deri" aria-label="Vlera maksimale" {...field("value_max")} />
      </fieldset>
      <Button type="submit" variant="secondary" size="sm" className="w-full">
        Apliko datat dhe vlerat
      </Button>

      <div className="space-y-1.5">
        <label htmlFor={`${uid}-inst`} className="text-sm font-bold">
          Institucioni
        </label>
        <Select
          id={`${uid}-inst`}
          value={sp.get("institution") ?? ""}
          onChange={(e) => setOne("institution", e.target.value)}
        >
          <option value="">Të gjitha</option>
          {institutions.data?.items.map((i) => (
            <option key={i.id} value={i.id}>
              {i.name}
            </option>
          ))}
        </Select>
      </div>

      {companyId && (
        <div className="flex items-start justify-between gap-2 bg-surface-2 px-3 py-2 text-base">
          <span>
            <span className="block text-sm text-muted">Fituesi</span>
            {company.data?.name ?? `#${companyId}`}
          </span>
          <button
            type="button"
            onClick={() => setOne("company", "")}
            className="rounded p-1 text-muted hover:text-text"
            aria-label="Hiq filtrin e fituesit"
          >
            <X className="size-4" />
          </button>
        </div>
      )}

      <CheckGroup
        legend="Niveli i rrezikut"
        name="level"
        options={[...LEVELS].reverse().map((l) => ({ code: l.code, label: l.label }))}
        selected={sp.getAll("level")}
        onToggle={toggle}
      />

      <CheckGroup
        legend="Nënsektori"
        name="subsector"
        options={meta.subsectors.map((s) => ({ code: s.code, label: s.name }))}
        selected={sp.getAll("subsector")}
        onToggle={toggle}
      />

      <div className="space-y-3">
        <p className="border-t border-border pt-3 text-sm text-muted">
          <strong className="text-text">Sinjalet.</strong> Shfaqen vetëm tenderët ku janë ndezur{" "}
          <strong className="text-text">të gjithë</strong> sinjalet e zgjedhur.
        </p>
        {groups.map((g) => (
          <CheckGroup
            key={g}
            legend={FLAG_GROUP_LABELS[g] ?? g}
            name="flag"
            options={meta.flags
              .filter((f) => f.group === g)
              .map((f) => ({ code: f.code, label: FLAG_SHORT[f.code] ?? f.label, title: f.label }))}
            selected={sp.getAll("flag")}
            onToggle={toggle}
          />
        ))}
      </div>
    </form>
  );
}

const MODEL_TEXT: Record<ModelCode, { name: string; note: string }> = {
  v3: { name: "v3", note: "modeli i aplikacionit" },
  v2: { name: "v2", note: "modeli i mëparshëm" },
};

/** v3 / v2: which risk model ranks this list. Kept in the URL (?model=v2). */
function ModelSwitch({ meta }: { meta: RiskMeta }) {
  const [sp, setSp] = useSearchParams();
  const appModel = meta.default_model ?? DEFAULT_MODEL;
  const current: ModelCode = sp.get("model") === "v2" ? "v2" : modelOf(sp) === appModel ? appModel : "v2";
  const available = new Map((meta.models ?? []).map((m) => [m.code, m.version]));
  const choose = (m: ModelCode) => {
    const next = new URLSearchParams(sp);
    if (m === appModel) next.delete("model");
    else next.set("model", m);
    next.delete("page");
    setSp(next);
  };
  return (
    <fieldset className="space-y-2">
      <legend className="mb-1 text-sm font-bold">Modeli i rrezikut që rendit listën</legend>
      <div className="grid max-w-xl gap-2 sm:grid-cols-2">
        {(Object.keys(MODEL_TEXT) as ModelCode[]).map((m) => {
          const missing = m !== appModel && !available.get(m);
          return (
            <label
              key={m}
              title={missing ? `Modeli ${m} nuk është llogaritur ende në këtë bazë të dhënash.` : undefined}
              className={cx(
                "flex items-center gap-2.5 border px-3 py-2.5 text-base",
                "has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2",
                missing ? "cursor-not-allowed opacity-60" : "cursor-pointer",
                current === m
                  ? "border-rule bg-primary text-primary-fg"
                  : "border-border bg-surface hover:bg-surface-2",
              )}
            >
              <input
                type="radio"
                name="risk-model"
                value={m}
                checked={current === m}
                disabled={missing}
                onChange={() => choose(m)}
                className="size-4 accent-current"
              />
              <span>
                <span className="font-bold">Modeli {MODEL_TEXT[m].name}</span>{" "}
                <span className={current === m ? "" : "text-muted"}>· {MODEL_TEXT[m].note}</span>
              </span>
            </label>
          );
        })}
      </div>
      {current !== appModel && (
        <Alert tone="warning" title="Po shihni renditjen e modelit të mëparshëm, v2">
          Vetëm kjo listë dhe eksporti i saj CSV përdorin v2. Faqja e çdo tenderi, profilet,
          institucionet, paneli dhe dosjet PDF tregojnë modelin v3. Rezultati v2 krahason
          tenderin vetëm me nënsektorin e vet.
        </Alert>
      )}
    </fieldset>
  );
}

function Pager({ page, pages, onPage }: { page: number; pages: number; onPage: (p: number) => void }) {
  if (pages <= 1) return null;
  return (
    <nav aria-label="Faqet" className="flex items-center justify-between gap-3 border-t-2 border-rule py-4 text-base">
      <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>
        <ChevronLeft className="size-4" aria-hidden="true" />
        Para
      </Button>
      <span className="text-muted">
        Faqja {formatNumber(page)} nga {formatNumber(pages)}
      </span>
      <Button variant="secondary" size="sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>
        Pas
        <ChevronRight className="size-4" aria-hidden="true" />
      </Button>
    </nav>
  );
}

export function TendersPage() {
  const [sp, setSp] = useSearchParams();
  const meta = useQuery({
    queryKey: ["risk-meta"],
    queryFn: () => api<RiskMeta>("/api/risk/meta"),
    staleTime: 5 * 60_000,
  });
  const path = searchApiPath(sp, PAGE_SIZE);
  const result = useQuery({
    queryKey: ["tenders", path],
    queryFn: () => api<SearchResult>(path),
    placeholderData: keepPreviousData,
  });
  const active = countActive(sp);
  const page = result.data?.page ?? 1;

  const setPage = (p: number) => {
    const next = new URLSearchParams(sp);
    if (p > 1) next.set("page", String(p));
    else next.delete("page");
    setSp(next);
    window.scrollTo({ top: 0 });
  };
  const setSort = (s: string) => {
    const next = new URLSearchParams(sp);
    if (s === "score_desc") next.delete("sort");
    else next.set("sort", s);
    next.delete("page");
    setSp(next);
  };

  if (meta.isPending) return <PageLoader />;
  if (meta.isError)
    return (
      <Alert tone="danger" title="Faqja nuk u ngarkua">
        {meta.error.message}
      </Alert>
    );

  return (
    <div className="space-y-6">
      <PageHeader title="Tenderët">
        Më të rrezikshmit së pari. Filtrat ruhen në adresë, ndaj një kërkim mund të ndahet si lidhje.
      </PageHeader>

      <ModelSwitch meta={meta.data} />

      <div className="grid gap-8 lg:grid-cols-[19rem_minmax(0,1fr)] lg:gap-12 3xl:grid-cols-[21rem_minmax(0,1fr)] 3xl:gap-16">
        <aside>
          <details className="group lg:hidden">
            <summary className="cursor-pointer border-2 border-rule bg-surface px-4 py-3 text-base font-bold">
              Filtrat {active > 0 ? `(${active})` : ""}
            </summary>
            <div className="mt-2 border border-border bg-surface p-4">
              <Filters meta={meta.data} />
            </div>
          </details>
          <div className="hidden border-t-[3px] border-rule pt-4 lg:block">
            <Filters meta={meta.data} />
          </div>
        </aside>

        <section className="min-w-0 space-y-4" aria-label="Rezultatet">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-base text-muted" aria-live="polite">
              {result.data ? (
                <>
                  <span className="text-2xl font-extrabold text-text">
                    {formatNumber(result.data.total)}
                  </span>{" "}
                  tenderë
                  {active > 0 && (
                    <>
                      {" "}
                      ·{" "}
                      <button
                        type="button"
                        className="link text-text"
                        onClick={() => {
                          // Clearing the filters keeps the chosen model.
                          const keep = new URLSearchParams();
                          if (sp.get("model")) keep.set("model", sp.get("model")!);
                          setSp(keep);
                        }}
                      >
                        pastro filtrat ({active})
                      </button>
                    </>
                  )}
                </>
              ) : (
                "…"
              )}
              {result.isFetching && <Spinner className="ml-2 inline size-3.5" />}
            </p>
            <div className="flex flex-wrap items-center gap-2">
              <div className="w-64">
                <Select
                  aria-label="Renditja"
                  className="h-10 py-1"
                  value={sp.get("sort") ?? "score_desc"}
                  onChange={(e) => setSort(e.target.value)}
                >
                  {SORTS.map((s) => (
                    <option key={s.code} value={s.code}>
                      {s.label}
                    </option>
                  ))}
                </Select>
              </div>
              <a
                href={exportPath(sp)}
                download
                className={cx(
                  "inline-flex h-10 items-center gap-2 border border-rule bg-surface px-3 text-base font-semibold hover:bg-surface-2",
                  result.data?.total === 0 && "pointer-events-none opacity-60",
                )}
              >
                <Download className="size-4" aria-hidden="true" />
                Eksporto CSV
              </a>
            </div>
          </div>

          {result.isError && (
            <Alert tone="danger" title="Kërkimi nuk u krye">
              {result.error.message}
            </Alert>
          )}

          <div className="min-w-0">
            {result.isPending ? (
              <PageLoader />
            ) : result.data && result.data.items.length === 0 ? (
              <EmptyState title="Asnjë tender me këta filtra">
                Hiqni një ose më shumë filtra. Treguesit e zgjedhur duhet të jenë ndezur të gjithë
                në të njëjtin tender.
              </EmptyState>
            ) : (
              result.data && (
                <>
                  <TenderTable items={result.data.items} />
                  <Pager page={page} pages={result.data.pages} onPage={setPage} />
                </>
              )
            )}
          </div>

          <p className="text-sm text-muted">
            Eksporti CSV ka të gjithë tenderët e filtruar dhe një shënim: të dhëna sintetike, sipas
            statistikave të Veljanov &amp; Fazekas (2026), licenca CC BY-NC-SA 4.0. {meta.data.disclaimer}
          </p>
        </section>
      </div>
    </div>
  );
}
