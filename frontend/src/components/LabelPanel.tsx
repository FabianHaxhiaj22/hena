import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { useId, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { api, post } from "../lib/api";
import {
  LABEL_BY_CODE,
  LABELS,
  labelsPath,
  NOTE_MAX,
  type LabelCode,
  type ReviewQueue,
  type TenderLabel,
  type TenderLabels,
} from "../lib/feedback";
import { formatDateTime, formatNumber } from "../lib/format";
import { Alert } from "./ui/Alert";
import { Button } from "./ui/Button";
import { cx } from "./ui/cx";
import { SkeletonLines } from "./ui/Spinner";

/** After a label is saved: the next tender the review queue suggests (not this one). */
function NextToReview({ current }: { current: number }) {
  const q = useQuery({
    queryKey: ["feedback", "next", 2],
    queryFn: () => api<ReviewQueue>("/api/feedback/next?limit=2"),
  });
  const next = q.data?.items.find((t) => t.id !== current);
  if (!next) return null;
  return (
    <Link to={`/tenderet/${next.id}`} className="link inline-flex items-center gap-1.5 font-semibold">
      Tenderi tjetër për shqyrtim <ArrowRight className="size-4" aria-hidden="true" />
    </Link>
  );
}

function LabelForm({ tenderId, data }: { tenderId: number; data: TenderLabels }) {
  const qc = useQueryClient();
  const mine = data.mine;
  const [label, setLabel] = useState<LabelCode | null>(mine?.label ?? null);
  const [note, setNote] = useState(mine?.note ?? "");
  const [saved, setSaved] = useState(false);
  const noteId = useId();
  const max = data.note_max || NOTE_MAX;

  const done = (next: TenderLabels) => {
    qc.setQueryData(["tender-labels", tenderId], next);
    qc.invalidateQueries({ queryKey: ["feedback"] });
  };
  const save = useMutation({
    mutationFn: () => post<TenderLabels>(labelsPath(tenderId), { label, note: note.trim() || null }),
    onSuccess: (next) => {
      done(next);
      setSaved(true);
    },
  });
  const withdraw = useMutation({
    mutationFn: () => api<TenderLabels>(labelsPath(tenderId), { method: "DELETE" }),
    onSuccess: (next) => {
      done(next);
      setSaved(false);
      setLabel(null);
      setNote("");
    },
  });

  const changed = label !== (mine?.label ?? null) || note.trim() !== (mine?.note ?? "");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (label && changed) save.mutate();
  };
  const error = save.error ?? withdraw.error;

  return (
    <form onSubmit={submit} className="space-y-5">
      <fieldset>
        <legend className="mb-2 text-sm font-semibold">Vlerësimi juaj</legend>
        <div className="grid gap-2 sm:grid-cols-3">
          {LABELS.map((l) => (
            <label
              key={l.code}
              className={cx(
                "flex cursor-pointer items-center gap-2.5 border px-3 py-3 text-base font-semibold",
                "has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2",
                label === l.code ? "border-rule bg-primary text-primary-fg" : "border-border bg-surface hover:bg-surface-2",
              )}
            >
              <input
                type="radio"
                name={`label-${tenderId}`}
                value={l.code}
                checked={label === l.code}
                onChange={() => setLabel(l.code)}
                className="size-4 accent-current"
              />
              {l.label}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="space-y-1.5">
        <label htmlFor={noteId} className="block text-sm font-semibold">
          Shënim (pa detyrim)
        </label>
        <textarea
          id={noteId}
          value={note}
          maxLength={max}
          rows={2}
          onChange={(e) => setNote(e.target.value)}
          aria-describedby={`${noteId}-hint`}
          className="block w-full rounded-[3px] border border-border bg-surface px-3 py-2 text-base focus:border-rule focus:ring-2 focus:ring-ring/25 focus:outline-none"
          placeholder="P.sh. afati 2 ditë pa arsye të shkruar."
        />
        <p id={`${noteId}-hint`} className="flex justify-between gap-4 text-sm text-muted">
          <span>Shkurt, pa emra personash. Shënimet nuk u shfaqen lexuesve.</span>
          <span aria-live="polite" className="whitespace-nowrap">
            {note.length} / {max}
          </span>
        </p>
      </div>
      {error && <Alert tone="danger">{error.message}</Alert>}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={!label || !changed} loading={save.isPending}>
          {mine ? "Ruaj ndryshimin" : "Ruaj vlerësimin"}
        </Button>
        {mine && (
          <Button variant="ghost" onClick={() => withdraw.mutate()} loading={withdraw.isPending}>
            Tërhiq vlerësimin
          </Button>
        )}
        {mine && !changed && (
          <p className="text-sm text-muted" role="status">
            {saved ? "U ruajt. " : ""}Vlerësuar {formatDateTime(mine.updated_at)}
            {mine.score_at_label !== null && `, kur rezultati ishte ${formatNumber(mine.score_at_label, 1)}`}.
          </p>
        )}
      </div>
      {saved && mine && !changed && <NextToReview current={tenderId} />}
    </form>
  );
}

function Others({ others }: { others: TenderLabel[] }) {
  if (others.length === 0)
    return <p className="text-base text-muted">Asnjë analist tjetër nuk e ka vlerësuar këtë tender.</p>;
  return (
    <ul className="divide-y divide-border border-y border-border">
      {others.map((o) => (
        <li key={o.user.id} className="space-y-1 py-3">
          <p className="flex flex-wrap items-baseline gap-x-2 text-base">
            <span className="font-semibold">{o.user.name}</span>
            <span>· {LABEL_BY_CODE[o.label].label}</span>
            <span className="text-sm text-muted">· {formatDateTime(o.updated_at)}</span>
          </p>
          {o.note && <p className="font-serif text-base text-muted">«{o.note}»</p>}
        </li>
      ))}
    </ul>
  );
}

/** Analysts and admins only: the caller renders it just for them, and the API refuses
 * viewers, so a viewer never sees a label or a note. */
export function LabelPanel({ tenderId }: { tenderId: number }) {
  const q = useQuery({
    queryKey: ["tender-labels", tenderId],
    queryFn: () => api<TenderLabels>(labelsPath(tenderId)),
  });
  if (q.isPending) return <SkeletonLines />;
  if (q.isError) return <Alert tone="danger">{q.error.message}</Alert>;
  const d = q.data;
  return (
    <div className="space-y-8">
      {/* Keyed by tender: opening another tender starts a fresh form. */}
      <LabelForm key={tenderId} tenderId={tenderId} data={d} />
      <div>
        <h3 className="mb-2 text-sm font-bold tracking-[0.07em] text-muted uppercase">
          Analistët e tjerë ({d.others.length})
        </h3>
        <Others others={d.others} />
      </div>
      <p className="text-sm text-muted">
        {d.notice}{" "}
        <Link to="/vleresimet" className="link">
          Të gjitha vlerësimet
        </Link>
      </p>
    </div>
  );
}
