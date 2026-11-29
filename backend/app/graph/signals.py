"""Run the whole graph analysis on two tables and return the network signals.

    analyse(tenders, bids, cfg) -> GraphResult

Tenders: tender_id, institution_id, winner_id, value, subsector, announced_on.
Bids:    tender_id, company_id.
Owners:  company_id, owner_key (optional; empty when the data has no ownership).

Nothing here reads or writes the v1 risk scores.
"""

import math
from dataclasses import dataclass, field

import pandas as pd

from app.graph.concentration import institution_concentration
from app.graph.config import GraphConfig
from app.graph.network import build_graph, communities, comp_node, inst_node, layout, win_edges
from app.graph.ownership import shared_owner_bidding, sister_pairs
from app.graph.rotation import participation, rotation_pairs


@dataclass
class GraphResult:
    edges: pd.DataFrame
    institutions: pd.DataFrame
    companies: pd.DataFrame
    tenders: pd.DataFrame
    pairs: pd.DataFrame
    sisters: set[tuple[int, int]] = field(default_factory=set)
    stats: dict = field(default_factory=dict)


def _co_bidders(part: pd.DataFrame) -> dict[int, int]:
    """Number of distinct other companies each company ever bid against."""
    by_tender = part.groupby("tender_id")["company_id"].agg(list)
    rivals: dict[int, set[int]] = {}
    for comps in by_tender:
        for c in comps:
            rivals.setdefault(c, set()).update(x for x in comps if x != c)
    return {c: len(s) for c, s in rivals.items()}


def analyse(
    tenders: pd.DataFrame,
    bids: pd.DataFrame,
    cfg: GraphConfig,
    all_company_ids: list[int] | None = None,
    owners: pd.DataFrame | None = None,
) -> GraphResult:
    edges = win_edges(tenders)
    g = build_graph(edges)
    membership, modularity = communities(g, cfg)
    pos = layout(g, membership, cfg.random_state)
    conc = institution_concentration(edges, cfg.top_k)
    pairs = rotation_pairs(tenders, bids, cfg.rotation)
    flagged = pairs[pairs["flagged"].astype(bool)]
    part = participation(tenders.dropna(subset=["institution_id"]), bids)
    sisters = sister_pairs(
        owners if owners is not None else pd.DataFrame(columns=["company_id", "owner_key"])
    )
    sister_bids = shared_owner_bidding(part, sisters)
    n_sisters: dict[int, int] = {}
    for a, b in sisters:
        n_sisters[a] = n_sisters.get(a, 0) + 1
        n_sisters[b] = n_sisters.get(b, 0) + 1
    sister_cobids: dict[int, int] = {}
    for hits in sister_bids.values():
        for c in {x for pair in hits for x in pair}:
            sister_cobids[c] = sister_cobids.get(c, 0) + 1

    # ------------------------------------------------------------ institutions
    inst = conc.copy()
    inst["community"] = [membership.get(inst_node(i)) for i in inst["institution_id"]]
    inst["layout_x"] = [pos.get(inst_node(i), (None, None))[0] for i in inst["institution_id"]]
    inst["layout_y"] = [pos.get(inst_node(i), (None, None))[1] for i in inst["institution_id"]]
    inst_pairs = flagged.groupby("institution_id").size()
    inst["rotation_pairs"] = [int(inst_pairs.get(i, 0)) for i in inst["institution_id"]]
    inst["top_k"] = cfg.top_k

    # --------------------------------------------------------------- companies
    totals = edges.groupby("institution_id")["value"].sum()
    e = edges.assign(buyer_share=edges["value"] / edges["institution_id"].map(totals))
    e["buyer_share"] = e["buyer_share"].where(e["institution_id"].map(totals) > 0)
    per_comp = e.groupby("company_id").agg(
        n_buyers=("institution_id", "nunique"),
        wins=("wins", "sum"),
        total_value=("value", "sum"),
        top_buyer_share=("buyer_share", "max"),
    )
    bid_counts = part.groupby("company_id")["tender_id"].nunique()
    rivals = _co_bidders(part)
    in_pairs = pd.concat([flagged["company_a_id"], flagged["company_b_id"]])
    pair_count = in_pairs.value_counts()
    best = pd.concat(
        [
            flagged[["company_a_id", "score"]].rename(columns={"company_a_id": "c"}),
            flagged[["company_b_id", "score"]].rename(columns={"company_b_id": "c"}),
        ]
    )
    best_score = best.groupby("c")["score"].max() if len(best) else pd.Series(dtype=float)

    ids = sorted(
        set(all_company_ids or [])
        | set(per_comp.index)
        | set(bid_counts.index.astype(int))
        | set(n_sisters)
    )
    # A company that never won has no win edge and no place in the drawing. If it has a
    # sister company (shared owner) in the graph, draw it right next to that sister, in
    # the sister's community, so the shared-owner link is visible on the page.
    sisters_of: dict[int, list[int]] = {}
    for a, b in sorted(sisters):
        sisters_of.setdefault(a, []).append(b)
        sisters_of.setdefault(b, []).append(a)
    placed_by_owner = 0
    comp_rows = []
    for c in ids:
        node = comp_node(c)
        has = c in per_comp.index
        community, xy = membership.get(node), pos.get(node)
        if xy is None:
            anchor = next((x for x in sisters_of.get(c, []) if comp_node(x) in pos), None)
            if anchor is not None:
                ax, ay = pos[comp_node(anchor)]
                angle = 2 * math.pi * ((c * 7) % 12) / 12
                xy = (
                    min(1.0, max(0.0, ax + 0.015 * math.cos(angle))),
                    min(1.0, max(0.0, ay + 0.015 * math.sin(angle))),
                )
                community = membership[comp_node(anchor)]
                placed_by_owner += 1
        comp_rows.append(
            {
                "company_id": int(c),
                "community": community,
                "n_buyers": int(per_comp.at[c, "n_buyers"]) if has else 0,
                "wins": int(per_comp.at[c, "wins"]) if has else 0,
                "bids": int(bid_counts.get(c, 0)),
                "total_value": float(per_comp.at[c, "total_value"]) if has else 0.0,
                "top_buyer_share": (
                    None
                    if not has or pd.isna(per_comp.at[c, "top_buyer_share"])
                    else float(per_comp.at[c, "top_buyer_share"])
                ),
                "n_co_bidders": int(rivals.get(c, 0)),
                "rotation_pairs": int(pair_count.get(c, 0)),
                "max_rotation_score": (float(best_score[c]) if c in best_score.index else None),
                "shared_owner_companies": int(n_sisters.get(c, 0)),
                "shared_owner_cobids": int(sister_cobids.get(c, 0)),
                "layout_x": xy[0] if xy else None,
                "layout_y": xy[1] if xy else None,
            }
        )
    comp = pd.DataFrame(comp_rows)

    # ----------------------------------------------------------------- tenders
    edge_key = edges.set_index(["institution_id", "company_id"])
    inst_idx = conc.set_index("institution_id")
    inst_wins = edges.groupby("institution_id")["wins"].sum()
    # Best flagged pair per (tender, winner).
    rot: dict[int, dict] = {}
    for p in flagged.sort_values("score", ascending=False).itertuples(index=False):
        for tid in p.tender_ids:
            if tid not in rot:
                rot[tid] = {
                    "a": int(p.company_a_id),
                    "b": int(p.company_b_id),
                    "score": float(p.score),
                    "alternation": float(p.alternation),
                    "p_no_meeting": float(p.p_no_meeting),
                    "p_chance": float(p.p_chance),
                    "cover_bids": int(p.cover_bids),
                    "co_bids_market": int(p.co_bids_market),
                    "wins_a": int(p.wins_a),
                    "wins_b": int(p.wins_b),
                    "subsector": p.subsector,
                }
    t_rows = []
    for r in tenders.itertuples(index=False):
        tid = int(r.tender_id)
        i = None if pd.isna(r.institution_id) else int(r.institution_id)
        w = None if pd.isna(r.winner_id) else int(r.winner_id)
        wc = membership.get(comp_node(w)) if w is not None else None
        ic = membership.get(inst_node(i)) if i is not None else None
        share_v = share_n = topk = hhi = None
        if i is not None and w is not None and (i, w) in edge_key.index:
            ev = edge_key.loc[(i, w)]
            tot = float(inst_idx.at[i, "total_value"])
            share_v = float(ev["value"]) / tot if tot > 0 else None
            share_n = float(ev["wins"]) / float(inst_wins[i])
            topk = float(inst_idx.at[i, "topk_share"])
            hhi = float(inst_idx.at[i, "hhi"])
        rp = rot.get(tid)
        partner = None
        if rp is not None and w is not None:
            partner = rp["b"] if w == rp["a"] else rp["a"]
        t_rows.append(
            {
                "tender_id": tid,
                "winner_community": wc,
                "institution_community": ic,
                "same_community": (wc == ic) if wc is not None and ic is not None else None,
                "winner_share_value": share_v,
                "winner_share_count": share_n,
                "buyer_topk_share": topk,
                "buyer_hhi": hhi,
                "shared_owner_cobid": tid in sister_bids,
                "shared_owner_pairs": sister_bids.get(tid),
                "rotation_flag": rp is not None,
                "rotation_score": rp["score"] if rp else None,
                "rotation_partner_id": partner,
                "evidence": (
                    {
                        k: rp[k]
                        for k in (
                            "alternation",
                            "p_no_meeting",
                            "p_chance",
                            "cover_bids",
                            "co_bids_market",
                            "wins_a",
                            "wins_b",
                            "subsector",
                        )
                    }
                    if rp
                    else None
                ),
            }
        )
    tend = pd.DataFrame(t_rows)

    sizes = pd.Series(membership).value_counts() if membership else pd.Series(dtype=int)
    stats = {
        "institutions": int(g.number_of_nodes() - len(per_comp)),
        "companies_in_graph": len(per_comp),
        "companies_total": len(comp),
        "edges": int(g.number_of_edges()),
        "communities": len(sizes),
        "largest_community": int(sizes.max()) if len(sizes) else 0,
        "modularity": round(modularity, 4),
        "candidate_pairs": len(pairs),
        "flagged_pairs": len(flagged),
        "rotation_tenders": len(rot),
        "shared_owner_pairs": len(sisters),
        "companies_placed_by_owner": placed_by_owner,
        "shared_owner_cobid_tenders": len(sister_bids),
    }
    return GraphResult(edges, inst, comp, tend, pairs, sisters, stats)
