import { useQuery } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
import { useState } from "react";
import { api, ApiError } from "../lib/api";
import { MODE_LABELS, type Explanation } from "../lib/ai";
import { Alert } from "./ui/Alert";
import { Button } from "./ui/Button";
import { Card, CardHeader } from "./ui/Card";

/**
 * "Ma shpjego" for one tender. Loaded only on request: with an API key the first request
 * calls the LLM (then the text is cached per set of facts).
 */
export function ExplainPanel({ tenderId }: { tenderId: number }) {
  const [asked, setAsked] = useState(false);
  const q = useQuery({
    queryKey: ["explanation", tenderId],
    queryFn: () => api<Explanation>(`/api/tenders/${tenderId}/explanation`),
    enabled: asked,
    staleTime: Infinity,
  });
  const e = q.data;
  return (
    <Card>
      <CardHeader
        title="Ma shpjego"
        description="Shpjegim i thjeshtë, i shkruar vetëm nga të dhënat e këtij tenderi."
        action={
          !e && (
            <Button size="sm" onClick={() => setAsked(true)} loading={q.isFetching}>
              <Sparkles className="size-4" aria-hidden="true" />
              Ma shpjego
            </Button>
          )
        }
      />
      <div className="space-y-3 px-5 py-4">
        {!asked && (
          <p className="text-sm text-muted">
            Me çelës API, teksti shkruhet nga modeli gjuhësor (Gemini) dhe kontrollohet: nëse
            përmban një numër ose emër që nuk është në të dhëna, shfaqet shablloni.
          </p>
        )}
        {q.isError && (
          <Alert tone="danger" title="Shpjegimi nuk u ngarkua">
            {q.error instanceof ApiError ? q.error.message : String(q.error)}
          </Alert>
        )}
        {e && (
          <>
            <p className="text-xs text-muted">
              {MODE_LABELS[e.mode]}
              {e.mode === "llm" && e.llm_model ? ` (${e.llm_model})` : ""}
              {e.cached ? " · nga memoria" : ""}
              {e.fallback_reason ? ` · shablloni u përdor: ${e.fallback_reason}` : ""}
            </p>
            {e.paragraphs.map((p, i) => (
              <p
                key={i}
                className={
                  i === e.paragraphs.length - 1 ? "text-sm font-medium text-muted" : "text-sm"
                }
              >
                {p}
              </p>
            ))}
          </>
        )}
      </div>
    </Card>
  );
}
