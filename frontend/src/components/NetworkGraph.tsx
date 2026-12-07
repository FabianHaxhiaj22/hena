import { Expand, Maximize2, Minimize2, Minus, Plus, RotateCcw } from "lucide-react";
import { memo, useCallback, useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { formatLek, formatNumber } from "../lib/format";
import {
  communityColor,
  communityLabel,
  type GraphNode,
  type NetworkGraph as Graph,
} from "../lib/network";
import { boxToViewBox, fitBox, panBy, zoomAt, type Box } from "../lib/viewport";
import { Term } from "./Term";
import { InfoTip } from "./ui/Alert";
import { cx } from "./ui/cx";

const S = 1000; // layout coordinates are 0–1; the SVG uses 0–1000
const FULL: Box = { x: -20, y: -20, w: S + 40, h: S + 40 };

function nodeSize(n: GraphNode): number {
  return Math.min(18, (n.kind === "institution" ? 5 : 4) + 1.8 * Math.sqrt(n.wins));
}

/** SVG point under a client (screen) point, through the SVG's own transform. */
function toSvg(svg: SVGSVGElement, clientX: number, clientY: number): { x: number; y: number } | null {
  const m = svg.getScreenCTM?.();
  if (!m) return null;
  const p = new DOMPoint(clientX, clientY).matrixTransform(m.inverse());
  return { x: p.x, y: p.y };
}

interface Props {
  graph: Graph;
  selectedId: string | null;
  community: number | null;
  onSelect: (id: string) => void;
  /** Links with fewer wins than this are hidden unless they touch the node in focus. */
  minWins: number;
  fullscreen: boolean;
  onToggleFullscreen: () => void;
  /** What a node's rotation_pairs count: graph 1.2 pairs (v2) or graph 1.3 groups (v3). */
  rotationUnit?: "pair" | "group";
}

/**
 * The buyer–supplier network as an SVG you can zoom (wheel, pinch, buttons), pan (drag)
 * and open full screen. Institutions are squares, companies circles, colour = group.
 * Hovering or selecting a node lights up its neighbours; weak links are hidden by default.
 */
export function NetworkGraph({
  graph,
  selectedId,
  community,
  onSelect,
  minWins,
  fullscreen,
  onToggleFullscreen,
  rotationUnit = "pair",
}: Props) {
  const svgRef = useRef<SVGSVGElement>(null);
  const wrapRef = useRef<HTMLDivElement>(null);
  const byId = useMemo(() => new Map(graph.nodes.map((n) => [n.id, n])), [graph]);

  const fitTo = useCallback(
    (c: number | null): Box => {
      const pts = (c === null ? graph.nodes : graph.nodes.filter((n) => n.community === c)).map((n) => ({
        x: n.x * S,
        y: n.y * S,
      }));
      return (c === null ? null : fitBox(pts, 40, 200)) ?? FULL;
    },
    [graph],
  );

  const [box, setBox] = useState<Box>(() => fitTo(community));
  // A new community choice re-frames the view.
  const [framed, setFramed] = useState(community);
  if (framed !== community) {
    setFramed(community);
    setBox(fitTo(community));
  }

  const [hovered, setHovered] = useState<string | null>(null);
  const focus = hovered ?? selectedId;

  const neighbours = useMemo(() => {
    const s = new Set<string>();
    if (!focus) return s;
    for (const e of [...graph.edges, ...(graph.owner_edges ?? [])]) {
      if (e.source === focus) s.add(e.target);
      if (e.target === focus) s.add(e.source);
    }
    return s;
  }, [graph, focus]);

  /* ------------------------------------------------------------- zoom and pan */
  const zoom = useCallback((factor: number, at?: { x: number; y: number }) => {
    setBox((b) => {
      const p = at ?? { x: b.x + b.w / 2, y: b.y + b.h / 2 };
      return zoomAt(b, factor, p.x, p.y);
    });
  }, []);

  // Wheel zoom needs a non-passive listener to keep the page from scrolling.
  useEffect(() => {
    const svg = svgRef.current;
    if (!svg) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const p = toSvg(svg, e.clientX, e.clientY);
      zoom(Math.exp(-e.deltaY * 0.0015), p ?? undefined);
    };
    svg.addEventListener("wheel", onWheel, { passive: false });
    return () => svg.removeEventListener("wheel", onWheel);
  }, [zoom]);

  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const moved = useRef(0);
  const pinch = useRef<number | null>(null);

  const onPointerDown = (e: React.PointerEvent<SVGSVGElement>) => {
    pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    moved.current = 0;
    if (pointers.current.size === 2) {
      const [a, b] = [...pointers.current.values()];
      pinch.current = Math.hypot(a!.x - b!.x, a!.y - b!.y);
    }
  };
  const onPointerMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const svg = svgRef.current;
    const prev = pointers.current.get(e.pointerId);
    if (!svg || !prev) return;
    const now = { x: e.clientX, y: e.clientY };
    pointers.current.set(e.pointerId, now);
    if (pointers.current.size === 2 && pinch.current) {
      const [a, b] = [...pointers.current.values()];
      const d = Math.hypot(a!.x - b!.x, a!.y - b!.y);
      const mid = toSvg(svg, (a!.x + b!.x) / 2, (a!.y + b!.y) / 2);
      if (d > 0 && mid) zoom(d / pinch.current, mid);
      pinch.current = d;
      moved.current += 10;
      return;
    }
    const p0 = toSvg(svg, prev.x, prev.y);
    const p1 = toSvg(svg, now.x, now.y);
    moved.current += Math.abs(now.x - prev.x) + Math.abs(now.y - prev.y);
    if (moved.current > 4) {
      if (!svg.hasPointerCapture(e.pointerId)) svg.setPointerCapture(e.pointerId);
      setHovered(null);
    }
    if (p0 && p1 && moved.current > 4) setBox((b) => panBy(b, p1.x - p0.x, p1.y - p0.y));
  };
  const onPointerUp = (e: React.PointerEvent<SVGSVGElement>) => {
    pointers.current.delete(e.pointerId);
    if (pointers.current.size < 2) pinch.current = null;
  };
  // A drag must not count as a click on the node it ended on.
  const select = useCallback(
    (id: string) => {
      if (moved.current > 4) return;
      onSelect(id);
    },
    [onSelect],
  );

  /* ------------------------------------------------------------ hover tooltip */
  const [tip, setTip] = useState<{ id: string; left: number; top: number; below: boolean } | null>(null);
  const hover = useCallback((id: string | null, target?: Element) => {
    setHovered(id);
    if (!id || !target || !wrapRef.current) return setTip(null);
    const r = target.getBoundingClientRect();
    const w = wrapRef.current.getBoundingClientRect();
    // Keep the 16rem tooltip inside the panel; show it below nodes near the top edge.
    const left = Math.max(136, Math.min(r.left + r.width / 2 - w.left, w.width - 136));
    const below = r.top - w.top < 150;
    setTip({ id, left, top: below ? r.bottom - w.top + 10 : r.top - w.top - 10, below });
  }, []);
  const tipNode = tip ? byId.get(tip.id) : undefined;

  const zoomedIn = box.w < 330;
  // Semantic zoom: marks shrink less than the view, so zooming in spreads a cluster apart.
  const scale = Math.min(1.4, Math.pow(box.w / FULL.w, 0.7));

  return (
    <div ref={wrapRef} className={cx("relative", fullscreen ? "h-full" : "")}>
      <div className="absolute top-3 left-3 z-10 flex flex-col border border-rule bg-surface shadow-sm">
        <ToolButton label="Zmadho" onClick={() => zoom(1.5)}>
          <Plus className="size-4" />
        </ToolButton>
        <ToolButton label="Zvogëlo" onClick={() => zoom(1 / 1.5)}>
          <Minus className="size-4" />
        </ToolButton>
        <ToolButton label="Përshtat në ekran" onClick={() => setBox(fitTo(community))}>
          <Expand className="size-4" />
        </ToolButton>
        <ToolButton label="Rikthe pamjen e plotë" onClick={() => setBox(FULL)}>
          <RotateCcw className="size-4" />
        </ToolButton>
        <ToolButton
          label={fullscreen ? "Dil nga ekrani i plotë" : "Ekran i plotë"}
          onClick={onToggleFullscreen}
          last
        >
          {fullscreen ? <Minimize2 className="size-4" /> : <Maximize2 className="size-4" />}
        </ToolButton>
      </div>

      <svg
        ref={svgRef}
        viewBox={boxToViewBox(box)}
        role="img"
        aria-label="Rrjeti i institucioneve dhe kompanive fituese"
        className={cx(
          "w-full cursor-grab touch-none bg-surface select-none active:cursor-grabbing",
          fullscreen ? "h-full" : "h-[min(74vh,760px)] min-h-[420px] 3xl:h-[min(78vh,920px)] 4xl:h-[min(80vh,1180px)]",
        )}
        preserveAspectRatio="xMidYMid meet"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onPointerLeave={(e) => {
          onPointerUp(e);
          hover(null);
        }}
      >
        <Edges graph={graph} byId={byId} focus={focus} community={community} minWins={minWins} />
        <OwnerEdges graph={graph} byId={byId} focus={focus} community={community} />
        <Nodes
          graph={graph}
          focus={focus}
          neighbours={neighbours}
          selectedId={selectedId}
          community={community}
          onSelect={select}
          onHover={hover}
          scale={scale}
        />
        {zoomedIn && (
          <Labels nodes={graph.nodes} box={box} focus={focus} neighbours={neighbours} scale={scale} />
        )}
      </svg>

      {tipNode && tip && (
        <div
          role="tooltip"
          className={cx(
            "pointer-events-none absolute z-20 w-64 -translate-x-1/2 border border-rule bg-surface px-3 py-2 text-sm shadow-lg",
            !tip.below && "-translate-y-full",
          )}
          style={{ left: tip.left, top: tip.top }}
        >
          <p className="font-bold">{tipNode.name}</p>
          <p className="text-muted">
            {tipNode.kind === "institution" ? "Institucion" : "Kompani"} · {communityLabel(tipNode.community)}
          </p>
          <p>
            {formatNumber(tipNode.wins)} {tipNode.kind === "institution" ? "tenderë me fitues" : "fitore"} ·{" "}
            {formatLek(tipNode.value)}
          </p>
          {tipNode.rotation_pairs > 0 && (
            <p className="font-semibold text-risk">
              {rotationUnit === "group"
                ? `${tipNode.rotation_pairs} grup${tipNode.rotation_pairs > 1 ? "e" : ""}`
                : `${tipNode.rotation_pairs} çift${tipNode.rotation_pairs > 1 ? "e" : ""}`}{" "}
              me rotacion të mundshëm
            </p>
          )}
          <p className="mt-1 text-muted">{neighbours.size} lidhje · kliko për detajet</p>
        </div>
      )}
    </div>
  );
}

function ToolButton({
  label,
  onClick,
  children,
  last,
}: {
  label: string;
  onClick: () => void;
  children: ReactNode;
  last?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className={cx(
        "grid size-10 place-items-center text-text hover:bg-surface-2",
        !last && "border-b border-border",
      )}
    >
      {children}
    </button>
  );
}

const Edges = memo(function Edges({
  graph,
  byId,
  focus,
  community,
  minWins,
}: {
  graph: Graph;
  byId: Map<string, GraphNode>;
  focus: string | null;
  community: number | null;
  minWins: number;
}) {
  return (
    <g className="net-edges net-fade-in">
      {graph.edges.map((e) => {
        const a = byId.get(e.source);
        const b = byId.get(e.target);
        if (!a || !b) return null;
        const touches = focus !== null && (e.source === focus || e.target === focus);
        if (!touches && e.wins < minWins) return null;
        const inside = community !== null && a.community === community && b.community === community;
        let opacity = 0.16;
        if (focus !== null) opacity = touches ? 0.9 : 0.04;
        else if (community !== null) opacity = inside ? 0.4 : 0.03;
        return (
          <line
            key={`${e.source}-${e.target}`}
            x1={a.x * S}
            y1={a.y * S}
            x2={b.x * S}
            y2={b.y * S}
            stroke={touches ? communityColor(a.community) : "var(--c-text)"}
            strokeOpacity={opacity}
            strokeWidth={(touches ? 1.4 : 0.8) + Math.min(2.2, Math.log2(e.wins) * 0.6)}
            vectorEffect="non-scaling-stroke"
          />
        );
      })}
    </g>
  );
});

const OwnerEdges = memo(function OwnerEdges({
  graph,
  byId,
  focus,
  community,
}: {
  graph: Graph;
  byId: Map<string, GraphNode>;
  focus: string | null;
  community: number | null;
}) {
  return (
    <g>
      {(graph.owner_edges ?? []).map((e) => {
        const a = byId.get(e.source);
        const b = byId.get(e.target);
        if (!a || !b) return null;
        const touches = focus !== null && (e.source === focus || e.target === focus);
        const faded =
          (focus !== null && !touches) ||
          (community !== null && a.community !== community && b.community !== community);
        return (
          <line
            key={`o-${e.source}-${e.target}`}
            data-testid="owner-edge"
            x1={a.x * S}
            y1={a.y * S}
            x2={b.x * S}
            y2={b.y * S}
            stroke="var(--c-risk)"
            strokeOpacity={faded ? 0.15 : 0.95}
            strokeWidth={touches ? 2.5 : 1.8}
            strokeDasharray="5 4"
            vectorEffect="non-scaling-stroke"
          >
            <title>{`Pronar i përbashkët: ${a.name} – ${b.name}`}</title>
          </line>
        );
      })}
    </g>
  );
});

const Nodes = memo(function Nodes({
  graph,
  focus,
  neighbours,
  selectedId,
  community,
  onSelect,
  onHover,
  scale,
}: {
  graph: Graph;
  focus: string | null;
  neighbours: Set<string>;
  selectedId: string | null;
  community: number | null;
  onSelect: (id: string) => void;
  onHover: (id: string | null, target?: Element) => void;
  scale: number;
}) {
  const dimmed = (n: GraphNode) =>
    (community !== null && n.community !== community) ||
    (focus !== null && n.id !== focus && !neighbours.has(n.id));
  // On load, each node drifts in from a little nearer the centre: outer ones a moment later.
  const settle = useMemo(() => {
    const xs = graph.nodes.map((n) => n.x * S);
    const ys = graph.nodes.map((n) => n.y * S);
    const cx = xs.reduce((a, b) => a + b, 0) / Math.max(1, xs.length);
    const cy = ys.reduce((a, b) => a + b, 0) / Math.max(1, ys.length);
    const far = Math.max(1, ...xs.map((x, i) => Math.hypot(x - cx, ys[i]! - cy)));
    return new Map(
      graph.nodes.map((n, i) => {
        const dx = cx - xs[i]!;
        const dy = cy - ys[i]!;
        return [
          n.id,
          {
            "--dx": `${(dx * 0.12).toFixed(1)}px`,
            "--dy": `${(dy * 0.12).toFixed(1)}px`,
            "--i": Math.round((Math.hypot(dx, dy) / far) * 180),
          } as CSSProperties,
        ];
      }),
    );
  }, [graph.nodes]);
  return (
    <g>
      {graph.nodes.map((n) => {
        const r = nodeSize(n) * scale;
        const selected = n.id === selectedId;
        const common = {
          fill: communityColor(n.community),
          fillOpacity: dimmed(n) ? 0.15 : 0.95,
          stroke: selected ? "var(--c-text)" : n.rotation_pairs > 0 ? "var(--c-risk)" : "var(--c-surface)",
          strokeWidth: selected ? 3 : n.rotation_pairs > 0 ? 2.5 : 1,
          vectorEffect: "non-scaling-stroke" as const,
          role: "button",
          tabIndex: -1,
          "aria-label": `${n.kind === "institution" ? "Institucion" : "Kompani"}: ${n.name}`,
          "aria-pressed": selected,
          onClick: () => onSelect(n.id),
          onPointerEnter: (e: React.PointerEvent<SVGElement>) => onHover(n.id, e.currentTarget),
          onPointerLeave: () => onHover(null),
          className: "net-node net-settle cursor-pointer",
          style: settle.get(n.id),
        };
        return n.kind === "institution" ? (
          <rect key={n.id} x={n.x * S - r} y={n.y * S - r} width={2 * r} height={2 * r} {...common} />
        ) : (
          <circle key={n.id} cx={n.x * S} cy={n.y * S} r={r} {...common} />
        );
      })}
    </g>
  );
});

/** Names next to the nodes once the view is zoomed in far enough to read them. */
function Labels({
  nodes,
  box,
  focus,
  neighbours,
  scale,
}: {
  nodes: GraphNode[];
  box: Box;
  focus: string | null;
  neighbours: Set<string>;
  scale: number;
}) {
  const size = box.w / 75;
  return (
    <g className="pointer-events-none" fontSize={size} fontFamily="inherit">
      {nodes
        .filter(
          (n) =>
            n.x * S > box.x && n.x * S < box.x + box.w && n.y * S > box.y && n.y * S < box.y + box.h &&
            (focus === null || n.id === focus || neighbours.has(n.id)),
        )
        .map((n) => (
          <text
            key={n.id}
            x={n.x * S + nodeSize(n) * scale + size * 0.3}
            y={n.y * S + size * 0.35}
            fill="var(--c-text)"
            stroke="var(--c-surface)"
            strokeWidth={size * 0.25}
            paintOrder="stroke"
            fontWeight={n.kind === "institution" ? 700 : 400}
          >
            {n.name}
          </text>
        ))}
    </g>
  );
}

/** What the marks mean. */
export function NetworkLegend({
  minWins,
  hiddenEdges,
  onToggleWeak,
}: {
  minWins: number;
  hiddenEdges: number;
  onToggleWeak: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm">
      <span className="inline-flex items-center gap-2">
        <svg width="14" height="14" aria-hidden="true">
          <rect x="1" y="1" width="12" height="12" fill="var(--c-muted)" />
        </svg>
        Institucion
      </span>
      <span className="inline-flex items-center gap-2">
        <svg width="14" height="14" aria-hidden="true">
          <circle cx="7" cy="7" r="6" fill="var(--c-muted)" />
        </svg>
        Kompani
      </span>
      <span className="inline-flex items-center gap-2">
        <svg width="16" height="16" aria-hidden="true">
          <circle cx="8" cy="8" r="6" fill="var(--c-muted)" stroke="var(--c-risk)" strokeWidth="2.5" />
        </svg>
        <Term t="rotacion">Rotacion</Term> i mundshëm
      </span>
      <span className="inline-flex items-center gap-2">
        <svg width="28" height="8" aria-hidden="true">
          <line x1="0" y1="4" x2="28" y2="4" stroke="var(--c-risk)" strokeWidth="2" strokeDasharray="5 4" />
        </svg>
        Pronar i përbashkët
      </span>
      <span className="inline-flex items-center gap-2">
        <svg width="28" height="8" aria-hidden="true">
          <line x1="0" y1="4" x2="28" y2="4" stroke="var(--c-text)" strokeWidth="2" strokeOpacity="0.5" />
        </svg>
        Fitore
        <InfoTip
          label="Si lexohet grafi"
          text={
            <>
              Çdo vijë lidh një institucion me një kompani që ka fituar te ai; më e trashë = më shumë fitore.
              Madhësia e kompanisë = fitoret. Ngjyrat janë grupe që punojnë kryesisht me njëri-tjetrin (metoda
              Louvain). Rrota e miut ose dy gishta për zmadhim, tërhiqni për ta lëvizur.
            </>
          }
        />
      </span>
      <button type="button" onClick={onToggleWeak} className="link font-semibold" aria-pressed={minWins <= 1}>
        {minWins > 1
          ? `Shfaq edhe ${formatNumber(hiddenEdges)} lidhjet me 1 fitore`
          : "Fshih lidhjet me 1 fitore"}
      </button>
    </div>
  );
}
