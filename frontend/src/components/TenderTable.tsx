import { Link } from "react-router";
import { formatDate, formatLek } from "../lib/format";
import type { TenderItem } from "../lib/platform";
import { FlagChips, RiskLevel } from "./RiskLevel";

/** Tenders as a table: level and score, title, institution, winner, value, indicators. */
export function TenderTable({
  items,
  hideInstitution = false,
  hideWinner = false,
}: {
  items: TenderItem[];
  hideInstitution?: boolean;
  hideWinner?: boolean;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[680px] text-left text-sm">
        <thead className="border-b border-border text-xs text-muted">
          <tr>
            <th className="px-4 py-2 font-medium">Rreziku</th>
            <th className="px-4 py-2 font-medium">Tenderi</th>
            {!(hideInstitution && hideWinner) && (
              <th className="px-4 py-2 font-medium">
                {hideInstitution ? "Fituesi" : hideWinner ? "Institucioni" : "Institucioni → fituesi"}
              </th>
            )}
            <th className="px-4 py-2 text-right font-medium">Oferta fituese</th>
            <th className="px-4 py-2 font-medium">Treguesit</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {items.map((t) => (
            <tr key={t.id} className="align-top hover:bg-surface-2/50">
              <td className="px-4 py-3">
                <RiskLevel level={t.level} score={t.score} />
              </td>
              <td className="max-w-80 px-4 py-3">
                <Link
                  to={`/tenderet/${t.id}`}
                  className="font-medium text-primary underline-offset-2 hover:underline"
                >
                  {t.title ?? t.key}
                </Link>
                <p className="text-xs text-muted">
                  {t.key} · {formatDate(t.announced_on)}
                  {t.subsector ? ` · ${t.subsector.name}` : ""}
                </p>
              </td>
              {!(hideInstitution && hideWinner) && (
                <td className="max-w-64 px-4 py-3">
                  {!hideInstitution && t.institution && (
                    <Link
                      to={`/institucionet/${t.institution.id}`}
                      className="block underline-offset-2 hover:text-primary hover:underline"
                    >
                      {t.institution.name}
                    </Link>
                  )}
                  {!hideWinner && t.winner && (
                    <Link
                      to={`/kompanite/${t.winner.id}`}
                      className={
                        hideInstitution
                          ? "block underline-offset-2 hover:text-primary hover:underline"
                          : "block text-xs text-muted underline-offset-2 hover:text-primary hover:underline"
                      }
                    >
                      {hideInstitution ? "" : "→ "}
                      {t.winner.name}
                    </Link>
                  )}
                </td>
              )}
              <td className="px-4 py-3 text-right whitespace-nowrap tabular-nums">
                {formatLek(t.value)}
                <p className="text-xs text-muted">
                  {t.num_bidders === null ? "" : `${t.num_bidders} ofertues`}
                </p>
              </td>
              <td className="px-4 py-3">
                <FlagChips codes={t.flags} max={2} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
