import { useQuery } from "@tanstack/react-query";
import { MessageSquareText } from "lucide-react";
import { useState } from "react";
import { api, ApiError } from "../lib/api";
import { fallbackReasonText, MODE_LABELS, type Explanation } from "../lib/ai";
import { Term } from "./Term";
import { Alert } from "./ui/Alert";
import { Button } from "./ui/Button";
import { Spinner } from "./ui/Spinner";

/**
 * "Ma shpjego" for one tender: a clear button, then the plain-language text in a panel.
 * Loaded only on request: with an API key the first request calls the LLM (then the text
 * is cached per set of facts).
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
  const body = e ? e.paragraphs.slice(0, -1) : [];
  const disclaimer = e ? e.paragraphs[e.paragraphs.length - 1] : null;

  return (
    <div className="border-2 border-rule">
      <div className="flex flex-wrap items-center gap-x-8 gap-y-4 bg-mast px-6 py-6 text-mast-fg sm:px-8">
        <div className="min-w-0 flex-1">
          <h3 className="text-2xl font-extrabold tracking-tight">Ma shpjego</h3>
          <p className="mt-1 max-w-[56ch] font-serif text-lg text-mast-muted">
            Një përmbledhje e shkurtër me fjalë të thjeshta, vetëm nga të dhënat e këtij tenderi.
          </p>
        </div>
        {!e && (
          <Button
            size="lg"
            variant="secondary"
            onClick={() => setAsked(true)}
            loading={q.isFetching}
            className="border-2 border-mast-fg"
          >
            {!q.isFetching && <MessageSquareText className="size-5" aria-hidden="true" />}
            Ma shpjego
          </Button>
        )}
      </div>

      {(asked || e) && (
        <div className="space-y-4 bg-surface px-6 py-6 sm:px-8" aria-live="polite">
          {q.isFetching && !e && (
            <p className="flex items-center gap-3 text-base text-muted">
              <Spinner className="size-5" /> Duke shkruar shpjegimin…
            </p>
          )}
          {q.isError && (
            <Alert tone="danger" title="Shpjegimi nuk u ngarkua">
              {q.error instanceof ApiError ? q.error.message : String(q.error)}
            </Alert>
          )}
          {e && (
            <>
              <div className="max-w-measure space-y-4 font-serif text-lg leading-relaxed">
                {body.map((p, i) => (
                  <p key={i}>{p}</p>
                ))}
              </div>
              {disclaimer && <p className="font-semibold">{disclaimer}</p>}
              <p className="border-t border-border pt-3 text-sm text-muted">
                {e.mode === "llm" ? (
                  <>
                    Shkruar nga një model gjuhësor (<Term t="LLM" />
                    {e.llm_model ? `, ${e.llm_model}` : ""}) dhe e kontrolluar: çdo numër dhe emër duhet të jetë te
                    të dhënat.
                  </>
                ) : (
                  <>{MODE_LABELS[e.mode]}: tekst i ndërtuar nga të dhënat.</>
                )}
                {e.cached ? " Nga memoria." : ""}
                {e.fallback_reason ? ` U përdor shablloni: ${fallbackReasonText(e.fallback_reason)}.` : ""}
              </p>
            </>
          )}
        </div>
      )}
    </div>
  );
}
