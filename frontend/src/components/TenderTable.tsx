import { Link } from "react-router";
import { formatDate, formatLek } from "../lib/format";
import type { TenderItem } from "../lib/platform";
import { useWide } from "../lib/useMediaQuery";
import { FlagChips, RiskLevel } from "./RiskLevel";

/**
 * Tenders as a table on wide screens and as cards on phones (no sideways scrolling):
 * level and score, title, institution and winner, value, fired indicators.
 */
export function TenderTable({
  items,
  hideInstitution = false,
  hideWinner = false,
}: {
  items: TenderItem[];
  hideInstitution?: boolean;
  hideWinner?: boolean;
}) {
  const wide = useWide();
  if (!wide) return <TenderCards items={items} hideInstitution={hideInstitution} hideWinner={hideWinner} />;
  return (
    <table className="w-full text-left text-base">
      <thead className="border-b-2 border-rule text-sm text-muted">
        <tr>
          <th className="py-2.5 pr-4 font-semibold">Rreziku</th>
          <th className="px-4 py-2.5 font-semibold">Tenderi</th>
          {!(hideInstitution && hideWinner) && (
            <th className="px-4 py-2.5 font-semibold">
              {hideInstitution ? "Fituesi" : hideWinner ? "Institucioni" : "Institucioni → fituesi"}
            </th>
          )}
          <th className="px-4 py-2.5 text-right font-semibold">Oferta fituese</th>
          <th className="py-2.5 pl-4 font-semibold">Sinjalet</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-border">
        {items.map((t) => (
          <tr key={t.id} className="align-top hover:bg-surface">
            <td className="py-3.5 pr-4">
              <RiskLevel level={t.level} score={t.score} />
            </td>
            <td className="max-w-[26rem] px-4 py-3.5 3xl:max-w-[36rem]">
              <Link to={`/tenderet/${t.id}`} className="font-semibold hover:underline">
                {t.title ?? t.key}
              </Link>
              <p className="text-sm text-muted">
                {t.key} · {formatDate(t.announced_on)}
                {t.subsector ? ` · ${t.subsector.name}` : ""}
              </p>
            </td>
            {!(hideInstitution && hideWinner) && (
              <td className="max-w-[20rem] px-4 py-3.5 3xl:max-w-[28rem]">
                {!hideInstitution && t.institution && (
                  <Link to={`/institucionet/${t.institution.id}`} className="block hover:underline">
                    {t.institution.name}
                  </Link>
                )}
                {!hideWinner && t.winner && (
                  <Link
                    to={`/kompanite/${t.winner.id}`}
                    className={hideInstitution ? "block hover:underline" : "block text-sm text-muted hover:underline"}
                  >
                    {hideInstitution ? "" : "→ "}
                    {t.winner.name}
                  </Link>
                )}
              </td>
            )}
            <td className="px-4 py-3.5 text-right whitespace-nowrap">
              <span className="font-semibold">{formatLek(t.value)}</span>
              <p className="text-sm text-muted">{t.num_bidders === null ? "" : `${t.num_bidders} ofertues`}</p>
            </td>
            <td className="py-3.5 pl-4">
              <FlagChips codes={t.flags} max={2} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function TenderCards({
  items,
  hideInstitution,
  hideWinner,
}: {
  items: TenderItem[];
  hideInstitution: boolean;
  hideWinner: boolean;
}) {
  return (
    <ul className="divide-y divide-border">
      {items.map((t) => (
        <li key={t.id} className="space-y-1.5 py-4">
          <div className="flex items-center justify-between gap-3">
            <RiskLevel level={t.level} score={t.score} />
            <span className="text-sm text-muted">{formatDate(t.announced_on)}</span>
          </div>
          <Link to={`/tenderet/${t.id}`} className="block text-lg leading-snug font-bold hover:underline">
            {t.title ?? t.key}
          </Link>
          <p className="font-serif text-base text-muted">
            {!hideInstitution && t.institution?.name}
            {!hideInstitution && !hideWinner && " → "}
            {!hideWinner && t.winner?.name}
          </p>
          <p className="text-base">
            <span className="font-semibold">{formatLek(t.value)}</span>
            {t.num_bidders !== null && <span className="text-muted"> · {t.num_bidders} ofertues</span>}
          </p>
          <FlagChips codes={t.flags} max={3} />
        </li>
      ))}
    </ul>
  );
}
