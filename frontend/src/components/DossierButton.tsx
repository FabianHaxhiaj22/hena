import { FileDown } from "lucide-react";

const dossierPath = (tenderId: number) => `/api/tenders/${tenderId}/dossier.pdf`;

/**
 * Downloads the tender's dossier, a PDF made on the server. A plain link, like the CSV
 * export: the session cookie goes with it, and the server refuses anyone not logged in.
 */
export function DossierButton({ tenderId }: { tenderId: number }) {
  return (
    <a
      href={dossierPath(tenderId)}
      download
      className="inline-flex h-10 items-center gap-2 border border-rule bg-surface px-3 text-base font-semibold hover:bg-surface-2"
    >
      <FileDown className="size-4" aria-hidden="true" />
      Shkarko dosjen (PDF)
    </a>
  );
}
