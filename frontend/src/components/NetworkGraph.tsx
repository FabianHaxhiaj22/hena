import { useMemo } from "react";
import { communityColor, type GraphNode, type NetworkGraph as Graph } from "../lib/network";

const S = 1000; // layout coordinates are 0–1; the SVG uses 0–1000
const PAD = 40;

function nodeSize(n: GraphNode): number {
  return Math.min(18, (n.kind === "institution" ? 5 : 4) + 1.8 * Math.sqrt(n.wins));
}

/**
 * The buyer–supplier network as a static SVG. Institutions are squares, companies are
 * circles, colour = community. Dashed orange lines join companies with a shared owner.
 * Positions come from the server (communities kept together). Selecting a community zooms to it; selecting a node highlights its links.
 */
export function NetworkGraph({
  graph,
  selectedId,
  community,
  onSelect,
}: {
  graph: Graph;
  selectedId: string | null;
  community: number | null;
  onSelect: (id: string) => void;
}) {
  const byId = useMemo(() => new Map(graph.nodes.map((n) => [n.id, n])), [graph]);

  const neighbours = useMemo(() => {
    const s = new Set<string>();
    if (!selectedId) return s;
    for (const e of [...graph.edges, ...(graph.owner_edges ?? [])]) {
      if (e.source === selectedId) s.add(e.target);
      if (e.target === selectedId) s.add(e.source);
    }
    return s;
  }, [graph, selectedId]);

  const viewBox = useMemo(() => {
    const pts =
      community === null ? graph.nodes : graph.nodes.filter((n) => n.community === community);
    if (pts.length === 0) return `0 0 ${S} ${S}`;
    const xs = pts.map((n) => n.x * S);
    const ys = pts.map((n) => n.y * S);
    const x0 = Math.min(...xs) - PAD;
    const y0 = Math.min(...ys) - PAD;
    const w = Math.max(Math.max(...xs) - Math.min(...xs) + 2 * PAD, 200);
    const h = Math.max(Math.max(...ys) - Math.min(...ys) + 2 * PAD, 200);
    return `${x0} ${y0} ${w} ${h}`;
  }, [graph, community]);

  const dimmed = (n: GraphNode) =>
    (community !== null && n.community !== community) ||
    (selectedId !== null && n.id !== selectedId && !neighbours.has(n.id));

  return (
    <svg
      viewBox={viewBox}
      role="img"
      aria-label="Rrjeti i institucioneve dhe kompanive fituese"
      className="h-[min(70vh,640px)] w-full touch-manipulation select-none"
      preserveAspectRatio="xMidYMid meet"
    >
      <g>
        {graph.edges.map((e) => {
          const a = byId.get(e.source);
          const b = byId.get(e.target);
          if (!a || !b) return null;
          const touches = selectedId !== null && (e.source === selectedId || e.target === selectedId);
          const inside = community !== null && a.community === community && b.community === community;
          let opacity = 0.12;
          if (selectedId !== null) opacity = touches ? 0.85 : 0.03;
          else if (community !== null) opacity = inside ? 0.35 : 0.02;
          return (
            <line
              key={`${e.source}-${e.target}`}
              x1={a.x * S}
              y1={a.y * S}
              x2={b.x * S}
              y2={b.y * S}
              stroke={touches ? communityColor(a.community) : "currentColor"}
              strokeOpacity={opacity}
              strokeWidth={touches ? 1.6 : 1}
              vectorEffect="non-scaling-stroke"
              className="text-muted"
            />
          );
        })}
      </g>
      <g>
        {(graph.owner_edges ?? []).map((e) => {
          const a = byId.get(e.source);
          const b = byId.get(e.target);
          if (!a || !b) return null;
          const touches = selectedId !== null && (e.source === selectedId || e.target === selectedId);
          const faded =
            (selectedId !== null && !touches) ||
            (community !== null && a.community !== community && b.community !== community);
          return (
            <line
              key={`o-${e.source}-${e.target}`}
              data-testid="owner-edge"
              x1={a.x * S}
              y1={a.y * S}
              x2={b.x * S}
              y2={b.y * S}
              stroke="var(--c-accent)"
              strokeOpacity={faded ? 0.12 : 0.9}
              strokeWidth={touches ? 2.5 : 1.6}
              strokeDasharray="5 4"
              vectorEffect="non-scaling-stroke"
            >
              <title>{`Pronar i përbashkët: ${a.name} – ${b.name}`}</title>
            </line>
          );
        })}
      </g>
      <g>
        {graph.nodes.map((n) => {
          const r = nodeSize(n);
          const color = communityColor(n.community);
          const selected = n.id === selectedId;
          const common = {
            fill: color,
            fillOpacity: dimmed(n) ? 0.15 : 0.95,
            stroke: selected ? "var(--c-text)" : n.rotation_pairs > 0 ? "var(--c-accent)" : "var(--c-surface)",
            strokeWidth: selected ? 3 : n.rotation_pairs > 0 ? 2.5 : 1,
            vectorEffect: "non-scaling-stroke" as const,
            role: "button",
            tabIndex: -1,
            "aria-label": `${n.kind === "institution" ? "Institucion" : "Kompani"}: ${n.name}`,
            "aria-pressed": selected,
            onClick: () => onSelect(n.id),
            className: "cursor-pointer",
          };
          return n.kind === "institution" ? (
            <rect key={n.id} x={n.x * S - r} y={n.y * S - r} width={2 * r} height={2 * r} rx={2} {...common}>
              <title>{n.name}</title>
            </rect>
          ) : (
            <circle key={n.id} cx={n.x * S} cy={n.y * S} r={r} {...common}>
              <title>{n.name}</title>
            </circle>
          );
        })}
      </g>
    </svg>
  );
}
