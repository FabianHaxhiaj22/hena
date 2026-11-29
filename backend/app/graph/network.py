"""The bipartite buyer–supplier network, Louvain communities and a drawing layout.

Nodes are institutions (``i:<id>``) and companies (``c:<id>``). An edge joins an
institution and a company when the company won at least one of the institution's
tenders. Each edge carries ``wins`` (number of tenders won) and ``value`` (sum of the
winning bids, lekë). Companies that never won anything have no edge and are not in the
graph; their bids still count for the rotation check (rotation.py).

Input tender table columns: tender_id, institution_id, winner_id, value.
"""

import math

import networkx as nx
import pandas as pd

from app.graph.config import GraphConfig


def inst_node(i: int) -> str:
    return f"i:{int(i)}"


def comp_node(c: int) -> str:
    return f"c:{int(c)}"


def win_edges(tenders: pd.DataFrame) -> pd.DataFrame:
    """One row per (institution, winning company): number of wins and their total value."""
    t = tenders.dropna(subset=["institution_id", "winner_id"])
    edges = (
        t.groupby(["institution_id", "winner_id"])
        .agg(wins=("tender_id", "count"), value=("value", lambda v: float(v.fillna(0).sum())))
        .reset_index()
        .rename(columns={"winner_id": "company_id"})
    )
    edges["institution_id"] = edges["institution_id"].astype(int)
    edges["company_id"] = edges["company_id"].astype(int)
    return edges.sort_values(["institution_id", "company_id"]).reset_index(drop=True)


def build_graph(edges: pd.DataFrame) -> nx.Graph:
    """Bipartite graph from the win edges. Node order is sorted, so results are repeatable."""
    g = nx.Graph()
    for i in sorted(edges["institution_id"].unique()):
        g.add_node(inst_node(i), kind="institution", entity_id=int(i), bipartite=0)
    for c in sorted(edges["company_id"].unique()):
        g.add_node(comp_node(c), kind="company", entity_id=int(c), bipartite=1)
    for r in edges.itertuples(index=False):
        g.add_edge(
            inst_node(r.institution_id),
            comp_node(r.company_id),
            wins=int(r.wins),
            value=float(r.value),
        )
    return g


def communities(g: nx.Graph, cfg: GraphConfig) -> tuple[dict[str, int], float]:
    """Louvain communities. Returns node → community number (0 = largest) and modularity.

    Louvain moves nodes between groups to maximise *modularity*: the share of edge weight
    inside groups minus what a random graph with the same degrees would have there.
    """
    if g.number_of_nodes() == 0:
        return {}, 0.0
    weight = cfg.community_weight
    parts = nx.community.louvain_communities(
        g, weight=weight, resolution=cfg.louvain_resolution, seed=cfg.random_state
    )
    # Stable numbering: largest first, ties broken by the smallest node name.
    parts = sorted((sorted(p) for p in parts), key=lambda p: (-len(p), p[0]))
    membership = {n: k for k, p in enumerate(parts) for n in p}
    q = nx.community.modularity(g, [set(p) for p in parts], weight=weight)
    return membership, float(q)


def layout(g: nx.Graph, membership: dict[str, int], seed: int) -> dict[str, tuple[float, float]]:
    """Positions in [0, 1] × [0, 1] that keep each community together.

    Each community gets a disc whose area grows with its size. The discs are placed
    largest first along a spiral without overlapping. The nodes inside a disc are laid
    out with a force-directed (spring) layout of that community's own edges.
    """
    if g.number_of_nodes() == 0:
        return {}
    groups: dict[int, list[str]] = {}
    for n in sorted(g.nodes):
        groups.setdefault(membership[n], []).append(n)

    placed: list[tuple[float, float, float]] = []  # (x, y, radius)
    pos: dict[str, tuple[float, float]] = {}
    for k in sorted(groups, key=lambda k: (-len(groups[k]), k)):
        nodes = groups[k]
        r = math.sqrt(len(nodes))
        cx, cy = _free_spot(placed, r)
        placed.append((cx, cy, r))
        if len(nodes) == 1:
            pos[nodes[0]] = (cx, cy)
            continue
        inner = nx.spring_layout(
            g.subgraph(nodes), weight="wins", seed=seed, scale=r * 0.85, center=(cx, cy)
        )
        pos.update({n: (float(p[0]), float(p[1])) for n, p in inner.items()})

    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    span = max(max(xs) - min(xs), max(ys) - min(ys)) or 1.0
    x0, y0 = min(xs), min(ys)
    return {n: ((x - x0) / span, (y - y0) / span) for n, (x, y) in pos.items()}


def _free_spot(placed: list[tuple[float, float, float]], r: float) -> tuple[float, float]:
    """First point on an outward spiral where a disc of radius r overlaps nothing."""
    if not placed:
        return 0.0, 0.0
    pad = 0.6
    t = 0.0
    while True:
        x, y = 0.35 * t * math.cos(t), 0.35 * t * math.sin(t)
        if all(math.hypot(x - px, y - py) >= r + pr + pad for px, py, pr in placed):
            return x, y
        t += 0.05
