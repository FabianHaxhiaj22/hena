import { useQuery } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
import { useState, type FormEvent } from "react";
import { api, ApiError } from "../lib/api";
import {
  MODE_LABELS,
  type Explanation,
  type TenderDocument,
  type TenderRef,
} from "../lib/ai";
import { formatNumber } from "../lib/format";
import { Alert } from "./ui/Alert";
import { Button } from "./ui/Button";
import { Card, CardHeader } from "./ui/Card";
import { Field, Input } from "./ui/Field";
import { Spinner } from "./ui/Spinner";

/** "Ma shpjego": look up a tender by key and show its plain-Albanian explanation. */
export function ExplainCard() {
  const [key, setKey] = useState("");
  const [submitted, setSubmitted] = useState<string | null>(null);

  const tender = useQuery({
    queryKey: ["tender-lookup", submitted],
    queryFn: () =>
      api<TenderRef>(
        `/api/tenders/lookup?key=${encodeURIComponent(submitted ?? "")}`,
      ),
    enabled: submitted !== null,
    retry: false,
  });
  const id = tender.data?.id;
  const explanation = useQuery({
    queryKey: ["explanation", id],
    queryFn: () => api<Explanation>(`/api/tenders/${id}/explanation`),
    enabled: id !== undefined,
    staleTime: Infinity,
  });
  const doc = useQuery({
    queryKey: ["tender-document", id],
    queryFn: () => api<TenderDocument>(`/api/tenders/${id}/document`),
    enabled: id !== undefined && tender.data?.has_document === true,
    retry: false,
  });

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    const k = key.trim();
    if (k) setSubmitted(k);
  };
  const error = tender.error ?? explanation.error;
  const analysis =
    doc.data?.analyses.find((a) => a.mode === "llm" && a.quantity !== null) ??
    doc.data?.analyses[0];

  return (
    <Card>
      <CardHeader
        title="Ma shpjego"
        description="Shpjegim i thjeshtë i sinjaleve të rrezikut të një tenderi, vetëm nga të dhënat e tij."
      />
      <div className="space-y-4 px-5 py-4">
        <form onSubmit={onSubmit} className="flex flex-wrap items-end gap-3">
          <div className="min-w-56 flex-1">
            <Field
              label="Kodi i tenderit"
              hint="p.sh. SIN-T-000123 ose numri i referencës"
            >
              {(fid, describedBy) => (
                <Input
                  id={fid}
                  aria-describedby={describedBy}
                  value={key}
                  onChange={(e) => setKey(e.target.value)}
                  placeholder="SIN-T-000123"
                />
              )}
            </Field>
          </div>
          <Button
            type="submit"
            loading={tender.isFetching || explanation.isFetching}
          >
            <Sparkles className="size-4" aria-hidden="true" />
            Ma shpjego
          </Button>
        </form>

        {error && (
          <Alert tone="danger" title="Shpjegimi nuk u ngarkua">
            {error instanceof ApiError ? error.message : String(error)}
          </Alert>
        )}

        {explanation.isPending && id !== undefined && (
          <Spinner className="size-5 text-muted" />
        )}
        {explanation.data && (
          <div className="space-y-3">
            <p className="text-xs text-muted">
              {tender.data?.key} · {MODE_LABELS[explanation.data.mode]}
              {explanation.data.llm_model && explanation.data.mode === "llm"
                ? ` (${explanation.data.llm_model})`
                : ""}
              {explanation.data.fallback_reason
                ? ` · ${explanation.data.fallback_reason}`
                : ""}
            </p>
            {explanation.data.paragraphs.map((p, i) => (
              <p
                key={i}
                className={
                  i === explanation.data.paragraphs.length - 1
                    ? "text-sm font-medium text-muted"
                    : "text-sm"
                }
              >
                {p}
              </p>
            ))}
          </div>
        )}

        {analysis && (
          <div className="rounded-lg border border-border bg-surface-2 px-4 py-3 text-sm">
            <p className="font-medium">
              Dokumenti i kritereve · {MODE_LABELS[analysis.mode]}
            </p>
            <p className="text-muted">
              {analysis.quantity !== null
                ? `Sasia: ${formatNumber(analysis.quantity)} ${analysis.unit ?? ""}`
                : "Sasia nuk u gjet"}
              {analysis.unit_price !== null
                ? ` · çmimi për njësi ≈ ${formatNumber(Math.round(analysis.unit_price))} lekë`
                : ""}
              {` · ${analysis.tailored_requirements.length} kërkesa të përshtatura`}
            </p>
          </div>
        )}
      </div>
    </Card>
  );
}
